#!/bin/sh
set -eu
export LC_ALL=C

# One site per machine: up.sh runs nginx on the main machine, on the host
# network, and passes the upstreams from cms.toml.
: "${INSTANCE:?}" "${CWS_UPSTREAMS:?}" "${AWS_UPSTREAM:?}"
SITE_HOST=${SITE_HOST:-contest.localhost}
BIND_ADDRESS=${BIND_ADDRESS:-127.0.0.1}
SITE_PORT=${SITE_PORT:-8081}
HTTP_PORT=${HTTP_PORT:-80}
HTTPS_PORT=${HTTPS_PORT:-443}
HTTPS_ENABLED=${HTTPS_ENABLED:-false}

CERT=/etc/nginx/certs/fullchain.pem
KEY=/etc/nginx/certs/privkey.pem
CONF=/etc/nginx/conf.d/default.conf
SNIP=/etc/nginx/snippets
ROUTES=/etc/nginx/routes

die() { printf 'nginx-entrypoint: ERROR: %s\n' "$*" >&2; exit 1; }

case "$SITE_HOST" in
    ''|.*|*.|-*|*-|*..*|*[!A-Za-z0-9._-]*) die "invalid SITE_HOST: $SITE_HOST" ;;
esac
[ "${#SITE_HOST}" -le 253 ] || die "SITE_HOST too long"
case "$BIND_ADDRESS" in
    ''|*[!A-Za-z0-9.:-]*) die "invalid BIND_ADDRESS: $BIND_ADDRESS" ;;
    *:*) BIND_ADDRESS="[$BIND_ADDRESS]" ;;
esac

case "$(printf '%s' "$HTTPS_ENABLED" | tr '[:upper:]' '[:lower:]')" in
    true)  HTTPS_ENABLED=true ;;
    false) HTTPS_ENABLED=false ;;
    *)     die "HTTPS_ENABLED must be true or false" ;;
esac
check_port() {
    case "$2" in ''|0*|*[!0-9]*) die "invalid $1: $2" ;; esac
    [ "$2" -le 65535 ] || die "$1 out of range"
}
check_port SITE_PORT "$SITE_PORT"
check_port HTTP_PORT "$HTTP_PORT"
check_port HTTPS_PORT "$HTTPS_PORT"

# CWS_UPSTREAMS is a space-separated list of HOST:PORT, IPv6 hosts in brackets.
case "$CWS_UPSTREAMS" in
    *[!]A-Za-z0-9.:\ []*) die "invalid CWS_UPSTREAMS: $CWS_UPSTREAMS" ;;
esac
CWS_SERVERS=
set -f # an IPv6 bracket is also a glob
for upstream in $CWS_UPSTREAMS; do
    case "$upstream" in
        \[*:*\]:*) host=${upstream%]:*}; host=${host#\[} ;;
        *:*:*|*[][]*) die "invalid ContestWebServer upstream: $upstream" ;;
        *:*) host=${upstream%:*} ;;
        *) die "invalid ContestWebServer upstream: $upstream" ;;
    esac
    case "$host" in ''|*[][]*) die "invalid ContestWebServer upstream: $upstream" ;; esac
    check_port "ContestWebServer upstream port" "${upstream##*:}"
    CWS_SERVERS="$CWS_SERVERS    server $upstream max_fails=1 fail_timeout=10s;
"
done
set +f
[ -n "$CWS_SERVERS" ] || die "CWS_UPSTREAMS is empty"

if [ "$HTTPS_ENABLED" = true ]; then
    [ -f "$CERT" ] && [ -r "$CERT" ] && [ -s "$CERT" ] || die "missing $CERT"
    [ -f "$KEY" ] && [ -r "$KEY" ] && [ -s "$KEY" ] || die "missing $KEY"
fi

mkdir -p "$SNIP" "$ROUTES"
cat > "$SNIP/proxy.conf" <<'EOF'
proxy_http_version 1.1;
proxy_set_header Connection "";
proxy_set_header Host $http_host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_set_header X-Forwarded-Host $http_host;
EOF

write_site() {
    {
        cat <<EOF
location = /admin { return 301 /admin/\$is_args\$args; }
location ^~ /admin/ {
    rewrite ^/admin/(.*)\$ /\$1 break;
    proxy_pass http://cst_aws;
    include ${SNIP}/proxy.conf;
    proxy_redirect http://\$http_host/ /admin/;
    proxy_redirect https://\$http_host/ /admin/;
    proxy_redirect http://cst_aws/ /admin/;
    proxy_redirect / /admin/;
    client_max_body_size 100m;
}
include ${ROUTES}/routes.conf;
EOF
        if [ "$INSTANCE" = testing ]; then
            printf 'location = /ranking { if ($request_method !~ ^(GET|HEAD)$) { return 403; } return 302 /ranking/testing/$is_args$args; }\n'
            printf 'location = /ranking/ { if ($request_method !~ ^(GET|HEAD)$) { return 403; } return 302 /ranking/testing/$is_args$args; }\n'
        else
            printf 'location = /ranking { if ($request_method !~ ^(GET|HEAD)$) { return 403; } return 404; }\n'
        fi
        cat <<EOF
location ^~ /ranking/ { if (\$request_method !~ ^(GET|HEAD)\$) { return 403; } return 404; }
location / {
    proxy_pass http://cst_cws;
    include ${SNIP}/proxy.conf;
    add_header Set-Cookie \$cst_set_route always;
    # A powered-off machine must not hold a request for the default minute.
    proxy_connect_timeout 3s;
    client_max_body_size 50m;
}
EOF
    } > "$SNIP/site.conf"
}

render_routes() {
    out=$1
    : > "$out"
    for f in /routes/*; do
        [ -f "$f" ] && [ ! -L "$f" ] || continue
        n=${f##*/}
        case "$n" in ''|*[!A-Za-z0-9_-]*) continue ;; esac
        [ "${#n}" -le 128 ] || continue
        sz=$(wc -c < "$f" 2>/dev/null | tr -d ' ') || continue
        case "$sz" in 5) ;; 6) [ "$(wc -l < "$f" | tr -d ' ')" -eq 1 ] || continue ;; *) continue ;; esac
        p=$(cat "$f" 2>/dev/null) || continue
        case "$p" in [1-9][0-9][0-9][0-9][0-9]) ;; *) continue ;; esac
        [ "$p" -ge 10001 ] && [ "$p" -le 10999 ] || continue
        cat >> "$out" <<EOF
location = /ranking/${n} { if (\$request_method !~ ^(GET|HEAD)\$) { return 403; } return 301 /ranking/${n}/\$is_args\$args; }
location ^~ /ranking/${n}/ {
    limit_except GET HEAD { deny all; }
    rewrite ^/ranking/${n}/(.*)\$ /\$1 break;
    proxy_pass http://127.0.0.1:${p};
    include ${SNIP}/proxy.conf;
    proxy_set_header Authorization "";
    proxy_redirect http://\$http_host/ /ranking/${n}/;
    proxy_redirect https://\$http_host/ /ranking/${n}/;
    proxy_redirect http://127.0.0.1:${p}/ /ranking/${n}/;
    proxy_redirect / /ranking/${n}/;
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 3600s;
}
EOF
    done
}

sync_routes() {
    render_routes "$ROUTES/.new"
    if [ -f "$ROUTES/routes.conf" ] && cmp -s "$ROUTES/.new" "$ROUTES/routes.conf"; then
        rm -f "$ROUTES/.new"
        return 0
    fi
    if [ -f "$ROUTES/routes.conf" ]; then cp "$ROUTES/routes.conf" "$ROUTES/.bak"; else rm -f "$ROUTES/.bak"; fi
    mv -f "$ROUTES/.new" "$ROUTES/routes.conf"
    if [ "$1" = reload ] && { ! nginx -t -q 2>/dev/null || ! nginx -s reload; }; then
        if [ -f "$ROUTES/.bak" ]; then mv -f "$ROUTES/.bak" "$ROUTES/routes.conf"; else : > "$ROUTES/routes.conf"; fi
        return 1
    fi
    rm -f "$ROUTES/.bak"
}

write_site
sync_routes init

secure=
[ "$HTTPS_ENABLED" != true ] || secure="; Secure"

{
    # Each web server has its own upstream block, so more can be added.
    cat <<EOF
server_tokens off;
absolute_redirect off;
server_names_hash_bucket_size 512;
# Each browser stays on one ContestWebServer, because a server keeps its users'
# notifications in memory. CMS's login cookie changes on every request and a
# school often shares one address, so nginx sets a random cookie of its own.
map \$cookie_cst_route \$cst_route {
    "~^[0-9a-f]{32}\$" \$cookie_cst_route;
    default \$request_id;
}
map \$cookie_cst_route \$cst_set_route {
    "~^[0-9a-f]{32}\$" "";
    default "cst_route=\$request_id; Path=/; HttpOnly; SameSite=Lax${secure}";
}
upstream cst_cws {
    hash \$cst_route consistent;
${CWS_SERVERS}}
upstream cst_aws { server ${AWS_UPSTREAM}; }
EOF
    if [ "$HTTPS_ENABLED" = true ]; then
        suf=""; [ "$HTTPS_PORT" != 443 ] && suf=":${HTTPS_PORT}"
        tls="ssl_certificate ${CERT}; ssl_certificate_key ${KEY};"
        cat <<EOF
ssl_protocols TLSv1.2 TLSv1.3;
ssl_session_cache shared:SSL:10m;
ssl_session_timeout 10m;
ssl_session_tickets off;
server { listen ${BIND_ADDRESS}:${HTTP_PORT} default_server; server_name _; return 404; }
server { listen ${BIND_ADDRESS}:${HTTP_PORT}; server_name ${SITE_HOST}; return 301 https://${SITE_HOST}${suf}\$request_uri; }
server { listen ${BIND_ADDRESS}:${SITE_PORT} default_server; server_name _; return 301 https://${SITE_HOST}${suf}\$request_uri; }
server { listen ${BIND_ADDRESS}:${HTTPS_PORT} ssl default_server; http2 on; server_name _; ${tls} return 404; }
server { listen ${BIND_ADDRESS}:${HTTPS_PORT} ssl; http2 on; server_name ${SITE_HOST}; ${tls} include ${SNIP}/site.conf; }
EOF
    else
        cat <<EOF
server { listen ${BIND_ADDRESS}:${HTTP_PORT} default_server; server_name _; return 404; }
server { listen ${BIND_ADDRESS}:${HTTP_PORT}; server_name ${SITE_HOST}; include ${SNIP}/site.conf; }
server { listen ${BIND_ADDRESS}:${SITE_PORT} default_server; server_name _; include ${SNIP}/site.conf; }
EOF
    fi
} > "$CONF"

nginx -t
nginx -g 'daemon off;' &
NGINX_PID=$!
SLEEP_PID=
trap '[ -n "$SLEEP_PID" ] && kill "$SLEEP_PID" 2>/dev/null || true; kill -QUIT "$NGINX_PID" 2>/dev/null || true; wait "$NGINX_PID" 2>/dev/null || true; exit 0' TERM INT QUIT

while kill -0 "$NGINX_PID" 2>/dev/null; do
    sleep 1 &
    SLEEP_PID=$!
    wait "$SLEEP_PID" 2>/dev/null || true
    SLEEP_PID=
    kill -0 "$NGINX_PID" 2>/dev/null || break
    sync_routes reload || true
done
wait "$NGINX_PID"
