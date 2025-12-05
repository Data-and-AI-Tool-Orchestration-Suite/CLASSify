-- USERS
BEGIN;

-- Create user roles table
CREATE TABLE IF NOT EXISTS user_roles(
    role_id INT NOT NULL PRIMARY KEY,
    role_name VARCHAR(255) NOT NULL
);

-- Create users for CiLogon table
CREATE TABLE IF NOT EXISTS users(
    id VARCHAR(255) NOT NULL PRIMARY KEY,
    email VARCHAR(255),
    first_name VARCHAR(255),
    last_name VARCHAR(255),
    full_name VARCHAR(255),
    eppn VARCHAR(255),
    idp VARCHAR(255),
    idp_name VARCHAR(255),
    affiliation VARCHAR(255),
    roles INT[] DEFAULT ARRAY[0],
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Create user_sessions table
CREATE TABLE IF NOT EXISTS user_sessions(
    session_id VARCHAR(36) NOT NULL PRIMARY KEY,
    user_id VARCHAR(255) NOT NULL,
    expires TIMESTAMP NOT NULL,
    token JSONB NOT NULL,
    CONSTRAINT user_sessions_users_id_fk FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE
);

-- Create users_accepted_agreement table
CREATE TABLE IF NOT EXISTS users_accepted_agreement(
    user_id VARCHAR(36) NOT NULL PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
);

COMMIT;

BEGIN;

INSERT INTO user_roles (role_id, role_name) VALUES
    (0, 'Default'),
    (1, 'Admin'),
    (2, 'User')
ON CONFLICT (role_id) DO NOTHING;
-- Add more roles here if necessary


-- Constraint for ensuring roles are valid
CREATE OR REPLACE FUNCTION check_roles_validity() 
RETURNS TRIGGER AS $$
BEGIN
    -- Check that every value in the roles array exists in user_roles
    IF EXISTS (
        SELECT 1 FROM unnest(NEW.roles) AS role_id 
        WHERE role_id NOT IN (SELECT role_id FROM public.user_roles)
    ) THEN
        RAISE EXCEPTION 'Invalid role_id in roles array';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER validate_roles
BEFORE INSERT OR UPDATE ON users
FOR EACH ROW EXECUTE FUNCTION check_roles_validity();
COMMIT;


BEGIN;
-- Insert initial user into the database as an Admin. <ADMIN_EPPN> will be updated to the .env value 
-- when the container is built
INSERT INTO users (id, eppn, roles) VALUES
    ('notloggedin_admin_user_id', '<ADMIN_EPPN>', ARRAY[(SELECT role_id FROM user_roles WHERE role_name = 'Admin')])
ON CONFLICT (id) DO NOTHING;

COMMIT;


-- TENANTS
BEGIN;

-- Create tenants table
CREATE TABLE IF NOT EXISTS tenants(
	id VARCHAR(36) PRIMARY KEY NOT NULL,
	name TEXT NOT NULL,
    can_self_manage BOOLEAN DEFAULT FALSE
);

-- Create tenant_roles table
CREATE TABLE IF NOT EXISTS tenant_roles(
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id)  ON UPDATE CASCADE ON DELETE CASCADE,
	role_id INT NOT NULL,
    role_name VARCHAR(255) NOT NULL,
    PRIMARY KEY(tenant_id, role_id)
);

-- Create tenant_users table
CREATE TABLE IF NOT EXISTS tenant_users(
    tenant_id VARCHAR(36),
    user_id VARCHAR(36) REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
    tenant_role INT NOT NULL,
    UNIQUE(tenant_id, user_id, tenant_role),
    PRIMARY KEY(tenant_id, user_id, tenant_role),
    CONSTRAINT fk_tenant_role FOREIGN KEY (tenant_id, tenant_role)
        REFERENCES tenant_roles(tenant_id, role_id)
        ON UPDATE CASCADE ON DELETE CASCADE
);

-- Create table to track current tenant for each user
CREATE TABLE IF NOT EXISTS users_current_tenants(
    user_id VARCHAR(36) PRIMARY KEY REFERENCES users(id) ON UPDATE CASCADE ON DELETE CASCADE,
    tenant_id VARCHAR(36) NOT NULL REFERENCES tenants(id)  ON UPDATE CASCADE ON DELETE CASCADE
);

CREATE OR REPLACE FUNCTION enforce_tenant_entry()
    RETURNS TRIGGER AS $$
BEGIN
    -- Check if the combination exists in tenant_users
    IF NOT EXISTS (
        SELECT 1 FROM tenant_users
        WHERE tenant_users.user_id = NEW.user_id
          AND tenant_users.tenant_id = NEW.tenant_id
    ) THEN
        RAISE EXCEPTION 'Invalid entry: user_id and tenant_id must exist in tenant_users';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER enforce_tenant_entry_trigger
    BEFORE INSERT OR UPDATE ON users_current_tenants
    FOR EACH ROW EXECUTE FUNCTION enforce_tenant_entry();


-- Create trigger to set new current tenant if all roles removed from user's current tenant.
-- If no tenants exist, throw an exception. The user should always have a tenant, or just
-- delete the user.
CREATE OR REPLACE FUNCTION update_or_delete_current_tenant() 
RETURNS TRIGGER AS $$
DECLARE 
    new_tenant VARCHAR(36);
BEGIN
    -- Check if the deleted tenant was the user's current tenant
    IF EXISTS (SELECT 1 FROM users_current_tenants WHERE user_id = OLD.user_id AND tenant_id = OLD.tenant_id) THEN
        -- Check if the user still has other roles in the same tenant
        IF EXISTS (SELECT 1 FROM tenant_users WHERE user_id = OLD.user_id AND tenant_id = OLD.tenant_id) THEN
            -- User still has roles in the tenant, so do nothing
            RETURN OLD;
        END IF;
        -- Find another tenant the user is associated with
        SELECT tenant_id INTO new_tenant 
        FROM tenant_users 
        WHERE user_id = OLD.user_id 
        LIMIT 1;
        -- If another tenant exists, update the current tenant
        IF FOUND THEN
            UPDATE users_current_tenants 
            SET tenant_id = new_tenant 
            WHERE user_id = OLD.user_id;
        ELSE
            -- If no other tenant exists, throw an error
            RAISE EXCEPTION 'User % has no other tenants. Cannot delete last tenant.', OLD.user_id;
        END IF;
    END IF;

    RETURN OLD;
END;
$$ LANGUAGE plpgsql;


DROP TRIGGER IF EXISTS ensure_valid_current_tenant ON tenant_users;

CREATE CONSTRAINT TRIGGER ensure_valid_current_tenant
AFTER DELETE ON tenant_users
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION update_or_delete_current_tenant();

-- Create trigger to set current tenant if not currently set
CREATE OR REPLACE FUNCTION after_insert_tenant_user()
RETURNS TRIGGER AS $$
BEGIN
    -- If the user does not have a current tenant, set the newly inserted one
    IF NOT EXISTS (SELECT 1 FROM users_current_tenants WHERE user_id = NEW.user_id) THEN
        INSERT INTO users_current_tenants (user_id, tenant_id)
        VALUES (NEW.user_id, NEW.tenant_id);
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER after_insert_tenant_user_trigger
AFTER INSERT ON tenant_users
FOR EACH ROW
EXECUTE FUNCTION after_insert_tenant_user();


-- Create tenant_styles table
CREATE TABLE IF NOT EXISTS tenant_styles(
	tenant_id VARCHAR(36) PRIMARY KEY REFERENCES tenants(id) ON UPDATE CASCADE ON DELETE CASCADE,
	styles JSONB DEFAULT '{}'
);

-- Add the default tenant 
INSERT INTO tenants (id, name, can_self_manage)
VALUES ('bad3c98b-e673-4547-bd3a-afe8f6fc5c68', 'University of Kentucky', true)
ON CONFLICT (id) DO NOTHING;

-- Add Admin role to the default tenant
INSERT INTO tenant_roles (tenant_id, role_id, role_name)
VALUES ('bad3c98b-e673-4547-bd3a-afe8f6fc5c68',
	(SELECT COALESCE(MAX(role_id), -1)+1 as new_role_id
	FROM tenant_roles
	WHERE tenant_id = 'bad3c98b-e673-4547-bd3a-afe8f6fc5c68'),
	'Admin');

-- Add User role to the default tenant
INSERT INTO tenant_roles (tenant_id, role_id, role_name)
VALUES ('bad3c98b-e673-4547-bd3a-afe8f6fc5c68',
	(SELECT COALESCE(MAX(role_id), -1)+1 as new_role_id
	FROM tenant_roles
	WHERE tenant_id = 'bad3c98b-e673-4547-bd3a-afe8f6fc5c68'),
	'User');

-- Add the ADMIN_EPPN user to the default tenant
INSERT INTO tenant_users (tenant_id, user_id, tenant_role)
VALUES ('bad3c98b-e673-4547-bd3a-afe8f6fc5c68', 'notloggedin_admin_user_id', 0);


-- Function to set tenant_id to current session's tenant_id
CREATE OR REPLACE FUNCTION set_tenant_id() RETURNS TRIGGER AS $$
BEGIN
    IF current_setting('site_session.tenant_id', true) IS NOT NULL THEN
        NEW.tenant_id := current_setting('site_session.tenant_id')::VARCHAR(36);
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE VIEW users_tenant_view AS
SELECT u.* FROM users u
INNER JOIN tenant_users tu ON u.id = tu.user_id
WHERE tu.tenant_id = current_setting('site_session.tenant_id')::VARCHAR(36)
GROUP BY u.id;

/*
INSTRUCTIONS FOR OBJECTS WITH TENANT SCOPE

These instructions are for objects that specifically exist on one tenant (i.e. Projects, API Keys)
    1. Add a column in the table of form:
        tenant_id VARCHAR(36) DEFAULT NULL REFERENCES tenants(id) ON DELETE CASCADE ON UPDATE CASCADE
    2. Add an index on this column for faster searching:
        CREATE INDEX IF NOT EXISTS idx_<YOUR_TABLE>_tenant_id
        ON <YOUR_TABLE>(tenant_id);
    3. Create a view for the object with tenant scope:
        CREATE OR REPLACE VIEW <YOUR_TABLE>_tenant_view AS
        SELECT * FROM <YOUR_TABLE>
        WHERE tenant_id = current_setting('site_session.tenant_id')::VARCHAR(36);
    4. Add the trigger to set tenant_id to current tenant on insert:
        CREATE OR REPLACE TRIGGER enforce_tenant_id
        BEFORE INSERT ON <YOUR_TABLE>
        FOR EACH ROW
        EXECUTE FUNCTION set_tenant_id();
    5. Replace instances of SELECT queries on <YOUR_TABLE> with <YOUR_TABLE>_tenant_view 
       in the PHP model file. This includes wherever those tables are joined.

These instructions are for objects that can exist on mulitple tenants (i.e. Users)
    1. Make a link table like tenant_users
    2. Make a view like users_tenant_view
*/



COMMIT;


-- PLUGINS
BEGIN;

-- Create plugins table
CREATE TABLE IF NOT EXISTS plugins(
    id INT NOT NULL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    description TEXT,
    active BOOLEAN NOT NULL DEFAULT FALSE
);

-- Insert plugins. This should be added to as new plugins are implemented
INSERT INTO plugins (id, name, display_name, description, active) VALUES
    (0, 'api_keys', 'API Keys', 'Allows users to create API Keys which can be used on specific routes.', FALSE)
    ON CONFLICT (id) DO NOTHING;
INSERT INTO plugins (id, name, display_name, description, active) VALUES
    (1, 'projects', 'Projects', 'Allows users to create projects and share elements.', FALSE)
    ON CONFLICT (id) DO NOTHING;
INSERT INTO plugins (id, name, display_name, description, active) VALUES
    (2, 'S3', 'S3 Management', 'Enables connection to S3 buckets on the server.', FALSE)
    ON CONFLICT (id) DO NOTHING;
INSERT INTO plugins (id, name, display_name, description, active) VALUES
    (3, 'LLM', 'LLM Operations', 'Enables connection to LLM servers through an OpenAI PHP library implementation.', FALSE)
    ON CONFLICT (id) DO NOTHING;
INSERT INTO plugins (id, name, display_name, description, active) VALUES
    (4, 'user_guide', 'User Guide', 'Creates a user guide page from markdown. Add /<ROOT_URL>/user_guide.md for functionality.', FALSE)
    ON CONFLICT (id) DO NOTHING;
INSERT INTO plugins (id, name, display_name, description, active) VALUES
    (5, 'user_agreement', 'User Agreement', 'Requires user to accept an agreement on first site access.', FALSE)
    ON CONFLICT (id) DO NOTHING;
INSERT INTO plugins (id, name, display_name, description, active) VALUES
    (6, 'site_banner', 'Site Banner', 'Displays a banner at the top of the site.', FALSE)
    ON CONFLICT (id) DO NOTHING;

COMMIT;

-- RESOURCES
BEGIN;

CREATE TABLE IF NOT EXISTS resources (
    id VARCHAR(36) PRIMARY KEY,
    type TEXT NOT NULL,  -- e.g. 'dataset', 'job'
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now(),
    tenant_id VARCHAR(36) DEFAULT NULL REFERENCES tenants(id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_resources_tenant_id
ON resources(tenant_id);

CREATE OR REPLACE VIEW resources_tenant_view AS
SELECT * FROM resources
WHERE tenant_id = current_setting('site_session.tenant_id')::VARCHAR(36);

CREATE OR REPLACE TRIGGER enforce_tenant_id
BEFORE INSERT ON resources
FOR EACH ROW
EXECUTE FUNCTION set_tenant_id();

CREATE TABLE IF NOT EXISTS resource_permissions (
    resource_id VARCHAR(36) NOT NULL REFERENCES resources(id) ON UPDATE CASCADE ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    permission TEXT NOT NULL CHECK (permission IN ('read', 'write', 'manage')),
    PRIMARY KEY(resource_id, user_id)
);

-- Function to enforce at least one manager per resource
-- One manager must remain on the resource to ensure it is
-- manageable at all times. If all managers should be removed,
-- the resource should instead be deleted.
CREATE OR REPLACE FUNCTION enforce_manage_permission()
RETURNS TRIGGER AS $$
BEGIN
    -- Only enforce if the parent resource still exists
    IF EXISTS (SELECT 1 FROM resources r WHERE r.id = OLD.resource_id) THEN
        -- If deleting or updating away from 'manage'
        IF (TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.permission = 'manage' AND NEW.permission <> 'manage')) THEN
            IF NOT EXISTS (
                SELECT 1
                FROM resource_permissions rp
                WHERE rp.resource_id = OLD.resource_id
                  AND rp.user_id <> OLD.user_id
                  AND rp.permission = 'manage'
            ) THEN
                RAISE EXCEPTION 'Cannot remove last manager from resource %', OLD.resource_id;
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Attach trigger
DROP TRIGGER IF EXISTS enforce_manage_permission_trigger ON resource_permissions;

CREATE CONSTRAINT TRIGGER enforce_manage_permission_trigger
AFTER DELETE OR UPDATE ON resource_permissions
DEFERRABLE INITIALLY IMMEDIATE
FOR EACH ROW
EXECUTE FUNCTION enforce_manage_permission();

COMMIT;


-- CLASSify SPECIFIC TABLES

BEGIN;

-- Create report table
CREATE TABLE Report(
    uuid VARCHAR(255) NOT NULL PRIMARY KEY,
    user_uuid VARCHAR(36) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    date_added TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    status VARCHAR(15) DEFAULT 'Processing' NOT NULL,
    task_id VARCHAR(32) DEFAULT NULL,
    column_changes TEXT DEFAULT NULL,
    comments VARCHAR(512) DEFAULT NULL,
    original_filename VARCHAR(300) DEFAULT NULL,
    tenant_id VARCHAR(36) DEFAULT NULL REFERENCES tenants(id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT report_users_fk FOREIGN KEY (user_uuid) REFERENCES users (id) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_report_tenant_id
ON Report(tenant_id);
-- IMPORTANT: This view must be recreated if you change the Report table
CREATE OR REPLACE VIEW reports_tenant_view AS
SELECT * FROM Report
WHERE current_setting('site_session.tenant_id', true) = ''
   OR tenant_id = current_setting('site_session.tenant_id', true)::VARCHAR(36);

CREATE OR REPLACE TRIGGER reports_enforce_tenant_id
BEFORE INSERT ON Report
FOR EACH ROW
EXECUTE FUNCTION set_tenant_id();

-- Create results table
CREATE TABLE Results(
    uuid VARCHAR(255) NOT NULL PRIMARY KEY,
    report_uuid VARCHAR(255) NOT NULL,
    user_uuid VARCHAR (36) NOT NULL,
    date_processed TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP NOT NULL,
    report_file VARCHAR(255),
    result_file VARCHAR(255),
    tenant_id VARCHAR(36) DEFAULT NULL REFERENCES tenants(id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT result_report_fk FOREIGN KEY (report_uuid) REFERENCES Report (uuid) ON DELETE CASCADE ON UPDATE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_results_tenant_id
ON Results(tenant_id);
-- IMPORTANT: This view must be recreated if you change the Results table
CREATE OR REPLACE VIEW results_tenant_view AS
SELECT * FROM Results
WHERE current_setting('site_session.tenant_id', true) = '' -- Session Tenant ID not set. Should only be used by backend calls
   OR tenant_id = current_setting('site_session.tenant_id')::VARCHAR(36);

CREATE OR REPLACE TRIGGER results_enforce_tenant_id
BEFORE INSERT ON Results
FOR EACH ROW
EXECUTE FUNCTION set_tenant_id();

--Create actions table
CREATE TABLE IF NOT EXISTS user_actions(
    uuid VARCHAR(255) NOT NULL PRIMARY KEY,
    user_uuid VARCHAR(36) NOT NULL,
    report_uuid VARCHAR(255) NOT NULL,
    time_performed TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    action_performed VARCHAR(255) NOT NULL,
    addl_info JSONB DEFAULT NULL
);

COMMIT;



-- See `./template_extensions.sql` for an example implementation of
-- a child table of resources
