<?php

    define('CONFIG_FILE', __DIR__ . '/config.php');
    define('CONTROLLERS_DIR', __DIR__ . '/controllers/');
    define('MODELS_DIR', __DIR__ . '/models/');
    define('UTILITIES_DIR', __DIR__ . '/utilities/');
    define('VIEWS_DIR', __DIR__ . '/views/');
    define('RESULTS_VIEWS_DIR', __DIR__ . '/views/results/');
    define('REPORTS_VIEWS_DIR', __DIR__ . '/views/reports/');
    define('BANNER_VIEWS_DIR', __DIR__ . '/views/banner/');

    /**
     * Define globally for all imported controllers
     */
    $CONFIG = include(CONFIG_FILE);
    $api_url = $CONFIG['api_url'];
    $api_key = $CONFIG['api_key'];
    $rootURL = $CONFIG["rootURL"];
    $PROJECT_NAME = $CONFIG["project_name"] ?? null;

    /**
     * Retrieves the data of a POST request from either the POST body
     * or the input file contents if data was passed by JSON. This 
     * function should be accessible to the entire codebase.
     * @return array
     */
    function getPostData(): array {
        // Try to get standard POST data
        if (!empty($_POST)) {
            return $_POST;
        }
    
        // Try to get JSON data from the request body
        $jsonInput = file_get_contents("php://input");
        $data = json_decode($jsonInput, true);
    
        // Ensure it's an array, return empty array if decoding fails
        return is_array($data) ? $data : [];
    }

    /**
     * Require utilities
     *
     * Importing db.php here creates a new PostgresDB session. Set
     * requirments for each session after page load, generally in 
     * the get_session() function.
     * (i.e.: Row Level Security, session tenant_id, etc.)
     */ 
    require_once UTILITIES_DIR . '/db.php';
    require_once UTILITIES_DIR . '/UUID.php';
    
    /**
     * Load S3 Plugin before other classes to make it available where necessary
     */
    include_once CONTROLLERS_DIR . '/PluginsController.php';
    if (Plugin::isPluginActiveByName("S3")){
        include_once UTILITIES_DIR . '/S3Utility.php';
    }
    if (Plugin::isPluginActiveByName("LLM")){
        include_once UTILITIES_DIR . '/LLMUtility.php';
    }

    /**
     * Include Controller class definitions
     */
    include_once CONTROLLERS_DIR . '/RootController.php';
    include_once CONTROLLERS_DIR . '/UsersController.php';
    include_once CONTROLLERS_DIR . '/TenantsController.php';
    include_once CONTROLLERS_DIR . '/ResourcesController.php';
    include_once CONTROLLERS_DIR . '/ReportsController.php';
    include_once CONTROLLERS_DIR . '/ResultsController.php';
    include_once CONTROLLERS_DIR . '/ActionsController.php';


    /**
     * Load Other Plugins
     */
    if (Plugin::isPluginActiveByName("api_keys")){
        include_once CONTROLLERS_DIR . '/APIKeyController.php';
    }
    if (Plugin::isPluginActiveByName("projects")){
        include_once CONTROLLERS_DIR . '/ProjectsController.php';
    }
    if (Plugin::isPluginActiveByName("site_banner")){
        include_once CONTROLLERS_DIR . '/SiteBannerController.php';
    }

    /**
     * Session Auth Helper Functions
     */
    include_once __DIR__ . '/session_auth.php';




    /* Initializing router and routes below */
    $router = new AltoRouter();

    /* RootController routes */
    try {
        $router->map('GET', $rootURL.'/', function() {
            RootController::index(get_session(["User", "Admin"]));
        }, 'dashboard');
        $router->map('GET', $rootURL.'/login', function() {
            RootController::login();
        }, 'login');
        $router->map('GET', $rootURL.'/callback', function() {
            RootController::callback();
        }, 'callback');
        $router->map('GET', $rootURL.'/logout', function() {
            RootController::logout(get_session(["User", "Admin", "Default"]));
        }, 'logout');
        $router->map('GET', $rootURL.'/no-access', function() {
            RootController::no_access(get_session(["User", "Admin", "Default"]));
        }, 'no-access');
        $router->map('GET', $rootURL.'/unauthorized', function() {
            // RootController::unauthorized(get_session()); // EASTER EGG
            RootController::no_access(get_session(["User", "Admin", "Default"]));
        }, 'unauthorized');
        $router->map('GET', $rootURL.'/user-guide', function() {
            RootController::userGuide(get_session(["User", "Admin", "Default"]));
        }, 'guide');
        $router->map('GET', $rootURL.'/health', function() {
            RootController::healthCheck();
        }, 'health-check');
    } catch (Exception $e) {
        die("Failed to create route(s) from RootController section: " . $e->getMessage());
    }

    /* Page1Controller routes */
    try {
        $router->map('GET', $rootURL.'/reports/prepare/[*:uuid]', function($uuid) {
            ReportsController::prepare(get_session(["User", "Admin"]), $uuid);
        }, 'report-prepare');
        $router->map('POST', $rootURL.'/reports/submit', function() {
            ReportsController::submit(get_session(["User", "Admin"], true));
        }, 'report-submit');
        $router->map('POST', $rootURL.'/reports/upload-testset', function() {
            ReportsController::uploadTestset(get_session(["User", "Admin"]));
        }, 'report-upload-testset');
        $router->map('POST', $rootURL.'/reports/submit-rerun', function() {
            ReportsController::submit_rerun(get_session(["User", "Admin"]));
        }, 'report-submit-rerun');
        $router->map('POST', $rootURL.'/reports/delete-retest', function() {
            ReportsController::delete_retest(get_session(["User", "Admin"]));
        }, 'report-delete-retest');
        $router->map('POST', $rootURL.'/reports/start-training-job', function() {
            ReportsController::startTrainingJob(get_session(["User", "Admin"], true));
        }, 'report-sstart-training-job');
        $router->map('POST', $rootURL.'/reports/set-column_changes', function() {
            ReportsController::setColumn_changes(get_session(["User", "Admin"], true));
        }, 'report-set-column-changes');
        $router->map('GET', $rootURL.'/reports/get-column_changes', function() {
            ReportsController::getColumn_changes(get_session(["User", "Admin"]));
        }, 'report-get-column-changes');
        $router->map('GET', $rootURL.'/reports/get-associated-files', function() {
            ReportsController::getAssociatedFiles(get_session(["User", "Admin"]));
        }, 'report-get-associated-files');
        $router->map('GET', $rootURL.'/reports/report-exists', function() {
            ReportsController::reportExists();
        }, 'report-exists');
        $router->map('GET', $rootURL.'/reports/prepare-parameters', function() {
            ReportsController::prepareParameters(get_session(["User", "Admin"]));
        }, 'report-prepare-parameters');
        $router->map('GET', $rootURL.'/reports/get-job-status', function() {
            ReportsController::getJobStatus(get_session(["User", "Admin"], true));
        }, 'report-get-job-status');
        $router->map('GET', $rootURL.'/reports/get-ml-opts', function() {
            ReportsController::getMLOpts(get_session(["User", "Admin"], true));
        }, 'report-get-ml-opts');
        $router->map('POST', $rootURL.'/reports/export-results', function() {
            ReportsController::exportResults(get_session(["User", "Admin"]));
        }, 'report-export-results');
        $router->map('POST', $rootURL.'/reports/download-image', function() {
            ReportsController::downloadImage(get_session(["User", "Admin"], true));
        }, 'report-download-image');
        $router->map('GET', $rootURL.'/reports/list', function() {
            ReportsController::listDT(get_session(["User", "Admin"], true));
        }, 'reports-list');
        $router->map('GET', $rootURL.'/reports/get-class-column-values', function() {
            ReportsController::getClassColumnValues(get_session(["User", "Admin"]));
        }, 'reports-get-class-column-values');
        $router->map('POST', $rootURL.'/reports/set-class-column-mapping', function() {
            ReportsController::setClassColumnMapping(get_session(["User", "Admin"]));
        }, 'reports-set-class-column-mapping');
        $router->map('POST', $rootURL.'/reports/update-processing', function() {
            ReportsController::update();
        }, 'reports-update');
        $router->map('POST', $rootURL.'/reports/delete', function() {
            ReportsController::delete(get_session(["User", "Admin"], true));
        }, 'reports-delete');
        $router->map('POST', $rootURL.'/reports/update-comment', function() {
            ReportsController::updatecomment(get_session(["User", "Admin"]));
        }, 'report-update-comment');
        $router->map('POST', $rootURL.'/reports/download-file', function() {
            ReportsController::downloadFile(get_session(["User", "Admin"]));
        }, 'report-download-file');
        $router->map('POST', $rootURL.'/reports/download-shap-file', function() {
            ReportsController::downloadShapFile(get_session(["User", "Admin"]));
        }, 'report-download-shap-file');
        $router->map('POST', $rootURL.'/reports/create-shap-row-graph', function() {
            ReportsController::downloadShapRowGraph(get_session(["User", "Admin"]));
        }, 'report-create-shap-row-graph');
        $router->map('POST', $rootURL.'/reports/retest-models', function() {
            ReportsController::retestModels(get_session(["User", "Admin"]));
        }, 'report-retest-models');
    } catch (Exception $e) {
        die("Failed to create route(s) from ReportController section: " . $e->getMessage());
    }

    /* ResultsController routes */
    try {
        $router->map('GET', $rootURL.'/result', function() {
            ResultsController::index(get_session(["User", "Admin"]));
        }, 'results-index');
        $router->map('GET', $rootURL.'/result/get-image-names', function() {
            ResultsController::getImageNames(get_session(["User", "Admin"]));
        }, 'results-get-image-names');
        $router->map('GET', $rootURL.'/result/get-output-log', function() {
            ResultsController::getOutputLog(get_session(["User", "Admin"]));
        }, 'results-get-output-log');
        $router->map('GET', $rootURL.'/result/[*:uuid]', function($uuid) {
            ResultsController::show(get_session(["User", "Admin"]), $uuid);
        }, 'results-show');
    } catch (Exception $e) {
        die("Failed to create route(s) from ResultsController section: " . $e->getMessage());
    }

    try { /* ActionsController routes */
        $router->map('POST', $rootURL.'/actions/update_action', function() {
            ActionsController::updateActions(get_session(["User", "Admin"], true));
        }, 'actions-update');
        $router->map('POST', $rootURL.'/actions/modify_action', function() {
            ActionsController::modifyAction();
        }, 'actions-modify');
//        $router->map('POST', $rootURL.'/actions/get_all_user_data', function() {
//            ActionsController::getAllUserData(get_session(["Admin"]));
//        }, 'actions-get-all-user-data');
        $router->map('GET', $rootURL.'/actions/get_recent_actions', function() {
            ActionsController::getRecentActions(get_session(["Admin"], true));
        }, 'actions-get-recent-actions');
    } catch (Exception $e) {
        die("Failed to create route(s) from ActionsController section: " . $e->getMessage());
    }

    try {
        /* UsersController routes */
        $router->map('GET', $rootURL.'/users', function() {
            UsersController::index(get_session(["Admin"]));
        }, 'users-index');
        $router->map('GET', $rootURL.'/users/list', function() {
            UsersController::listForDatatable(get_session(["Admin"]));
        }, 'users-for-datatable');
        $router->map('POST', $rootURL.'/users/submit', function() {
            UsersController::submit(get_session(["Admin"]));
        }, 'users-submit');
        $router->map('GET', $rootURL.'/users/get-roles', function() {
            UsersController::getRoles(get_session(["Admin"]));
        }, 'users-get-roles');
        $router->map('POST', $rootURL.'/users/delete', function() {
            UsersController::deleteUser(get_session(["Admin"]));
        }, 'users-delete');
        $router->map('GET', $rootURL.'/users/get-by-timestamp', function() {
            UsersController::getUsersByTimestamp(get_session(["Admin"], true));
        }, 'users-get-by-timestamp');
        if (Plugin::isPluginActiveByName("user_agreement")){
            $router->map('GET', $rootURL.'/users/accept-agreement', function() {
                UsersController::acceptAgreement(get_session());
            }, 'users-accept-agreement');
            $router->map('GET', $rootURL.'/users/reset-agreements', function() {
                UsersController::resetAgreements(get_session(["Admin"]));
            }, 'users-reset-agreement');
        }

    } catch (Exception $e) {
        die("Failed to create route(s) from UsersController section: " . $e->getMessage());
    }

    try {
        /* TenantsController routes */
        $router->map('GET', $rootURL.'/tenants', function() {
            TenantsController::index(get_session(["Admin"]));
        }, 'tenants-index');
        $router->map('GET', $rootURL.'/tenants/list', function() {
            TenantsController::listForDatatable(get_session(["Admin"]));
        }, 'tenants-for-datatable');
        $router->map('GET', $rootURL.'/tenants/get-tenants', function() {
            TenantsController::getTenants(get_session(["Admin"]));
        }, 'tenants-get-tenants');
        $router->map('POST', $rootURL.'/tenants/submit', function() {
            TenantsController::submit(get_session(["Admin"]));
        }, 'tenants-submit');
        $router->map('GET', $rootURL.'/tenants/list-by-user', function() {
            TenantsController::listByUser(get_session(["User", "Admin"]));
        }, 'tenants-list-by-user');
        $router->map('GET', $rootURL.'/tenants/[:tenantId]/get-roles', function($tenantId) {
            TenantsController::getRoles(get_session(["User", "Admin"]), $tenantId);
        }, 'tenants-get-roles-for-tenant');
        $router->map('POST', $rootURL.'/tenants/delete', function() {
            TenantsController::delete(get_session(["Admin"]));
        }, 'tenants-delete');
        $router->map('GET', $rootURL.'/tenants/[:tenantId]/manage', function($tenantId) {
            TenantsController::manage(get_session(["User", "Admin"]), $tenantId);
        }, 'tenants-manage');
        $router->map('GET', $rootURL.'/tenants/[:tenantId]/list-users', function($tenantId) {
            TenantsController::listUsers(get_session(["User", "Admin"]), $tenantId);
        }, 'tenants-list-users');
        $router->map('POST', $rootURL.'/tenants/[:tenantId]/submit-user', function($tenantId) {
            TenantsController::submitUser(get_session(["User", "Admin"]), $tenantId);
        }, 'tenants-submit-user');
        $router->map('POST', $rootURL.'/tenants/[:tenantId]/remove-user', function($tenantId) {
            TenantsController::removeUser(get_session(["User", "Admin"]), $tenantId);
        }, 'tenants-remove-user');
        $router->map('POST', $rootURL.'/tenants/switch-tenant', function() {
            TenantsController::switchTenant(get_session(["User", "Admin"]));
        }, 'tenants-switch-tenant');
        $router->map('POST', $rootURL.'/tenants/[:tenantId]/save-styles', function($tenantId) {
            TenantsController::saveStyles(get_session(["User", "Admin"]), $tenantId);
        }, 'tenants-save-styles');
    } catch (Exception $e) {
        die("Failed to create route(s) from TenantsController section: " . $e->getMessage());
    }

    try {
        /* PluginsController routes */
        $router->map('GET', $rootURL.'/plugins', function() {
            PluginsController::index(get_session(["Admin"]));
        }, 'plugins-index');
        $router->map('GET', $rootURL.'/plugins/list', function() {
            PluginsController::listForDatatable(get_session(["Admin"]));
        }, 'plugins-for-datatable');
        $router->map('GET', $rootURL.'/plugins/activate/[*:id]', function($id) {
            PluginsController::updateActivation(get_session(["Admin"]), $id, true);
        }, 'plugins-activate');
        $router->map('GET', $rootURL.'/plugins/deactivate/[*:id]', function($id) {
            PluginsController::updateActivation(get_session(["Admin"]), $id, false);
        }, 'plugins-deactivate');
        // Load API Key routes if plugin is active 
        if (Plugin::isPluginActiveByName("api_keys")){
            /* APIKeyController routes */
            try {
                $router->map('GET', $rootURL . '/api-keys', function() use ($config) {
                    APIKeyController::index(get_session(["User", "Admin"]));
                }, 'api-keys-index');
                $router->map('GET', $rootURL . '/api-keys/list', function() use ($config) {
                    APIKeyController::listForDatatable(get_session(["User", "Admin"]));
                }, 'api-keys-list');
                $router->map('POST', $rootURL . '/api-keys/save', function() use ($config) {
                    APIKeyController::save(get_session(["User", "Admin"]));
                }, 'api-keys-save');
                $router->map('POST', $rootURL . '/api-keys/delete', function() use ($config) {
                    APIKeyController::delete(get_session(["User", "Admin"]));
                }, 'api-keys-delete');
            } catch (Exception $e) {
                die("Failed to create route(s) from APIKeyController section: " . $e->getMessage());
            }
        }
        if (Plugin::isPluginActiveByName("projects")) {
            /* ProjectsController routes */
            try {
                $router->map('GET', $rootURL.'/projects', function() {
                    ProjectsController::index(get_session(["User", "Admin"]));
                }, 'projects-index');
                $router->map('GET', $rootURL.'/projects/list', function() {
                    ProjectsController::listForDatatable(get_session(["User", "Admin"]));
                }, 'projects-list');
                $router->map('GET', $rootURL.'/projects/[*:id]/list-members', function($id) {
                    ProjectsController::listMembers(get_session(["User", "Admin"]), $id, false);
                }, 'projects-list-members');
                $router->map('GET', $rootURL.'/projects/[:id]/list-unaffiliated-users', function($id) {
                    ProjectsController::listMembers(get_session(["User", "Admin"]), $id, true);
                }, 'projects-list-unaffililated-users');
                $router->map('POST', $rootURL.'/projects/[:id]/add-member', function($id) {
                    ProjectsController::addMember(get_session(["User", "Admin"]), $id);
                }, 'projects-add-member');
                $router->map('POST', $rootURL.'/projects/[:id]/remove-member', function($id) {
                    ProjectsController::removeMember(get_session(["User", "Admin"]), $id);
                }, 'projects-remove-member');
                $router->map('POST', $rootURL.'/projects/save', function() {
                    ProjectsController::save(get_session(["User", "Admin"]));
                }, 'projects-save');
                $router->map('POST', $rootURL.'/projects/delete', function() {
                    ProjectsController::delete(get_session(["User", "Admin"]));
                }, 'projects-delete');
                $router->map('GET', $rootURL.'/projects/[:id]/details', function($id) {
                    ProjectsController::details(get_session(["User", "Admin"]), $id);
                }, 'projects-details');
                if (Plugin::isPluginActiveByName("api_keys")) {
                    $router->map('GET', $rootURL . '/projects/[:id]/list-api-keys', function($id) use ($config) {
                        ProjectsController::listRelation(
                            get_session(["User", "Admin"]), 
                            $id,                // Project ID
                            "project_api_keys", // Link table name
                            "api_key",          // Link table field that matches the related table's reference field
                            ["name", "id"],     // List of fields in the related table to include in the filter
                            "api_keys",         // Related table name
                            "id"                // Related table reference field
                        );
                    }, 'projects-list-api-keys');
                }
                /**
                 * See /frontend/examples/routes.php for an example implementation of
                 * adding a related route.
                 */
            } catch (Exception $e) {
                die("Failed to create route(s) from ProjectsController section: " . $e->getMessage());
            }
        }
    } catch (Exception $e) {
        die("Failed to create route(s) from PluginsController section: " . $e->getMessage());
    }

    if (plugin::isPluginActiveByName("site_banner")) {
        try {
            $router->map('GET', $rootURL.'/banner-settings', function() {
                SiteBannerController::index(get_session(["Admin"]));
            }, 'banner-settings');
            $router->map('POST', $rootURL.'/set-banner', function() {
                SiteBannerController::setBanner(get_session(["Admin"]));
            }, 'banner-settings-set');
        } catch (Exception $e) {
            die("Failed to create route(s) from SiteBannerController section: " . $e->getMessage());
        }
    }


    $match = $router->match();

    // Call closure or throw 404 status
    if ($match && is_callable($match['target'])) {
        call_user_func_array($match['target'], $match['params']);
    } else {
        // No route was matched
        $from = $_SERVER['REQUEST_URI'];
        error_log("ROUTE NOT FOUND: " . $from);

        if (isJsonRequest()){
            http_response_code(404);
            header('Content-Type: application/json');
            $response = [
                'success' => false,
                'error' => 'Not Found',
                'error_message' => 'The requested resource was not found on this server.'
            ];
            echo json_encode($response);
        } else {
            if (strlen($from) > 20)
                $from = substr($from, 0, 20) . '...';
            $_SESSION['FLASH_ERROR'] = "No page exists at $from";

            $referer = isset($_SERVER['HTTP_REFERER']) ? $_SERVER['HTTP_REFERER'] : '';

            // Normalize: trim whitespace and trailing slash
            $normalize = function ($url) {
                $url = trim($url);            // remove whitespace
                $url = rtrim($url, "/");      // remove trailing slash
                return $url;
            };

            if(isset($_SERVER['HTTP_REFERER']) && $normalize($referer) !== $normalize($from)) {
                header('Location: ' . $_SERVER['HTTP_REFERER']);
            } else {
                header('Location: ' . $rootURL . '/');
            }
        }
    }
