FROM postgres:16.10-alpine
RUN apk add --no-cache sed

ARG ADMIN_EPPN
ARG PROJECT_NAME
ENV PROJECT_NAME=$PROJECT_NAME

COPY init.sql /init.sql
COPY template_extensions.sql /template_extensions.sql
# Only copy extensions if PROJECT_NAME=template
RUN if [ "$PROJECT_NAME" = "template" ]; then \
      cp /template_extensions.sql /docker-entrypoint-initdb.d/template_extensions.sql; \
    fi

RUN sed "s/<ADMIN_EPPN>/$ADMIN_EPPN/g" "/init.sql" > "/docker-entrypoint-initdb.d/init.sql"