#!/bin/sh
set -eu
export LC_ALL=C

TESTING_HOST=${TESTING_HOST:-test.localhost}
PRODUCTION_HOST=${PRODUCTION_HOST:-contest.localhost}
HTTPS_ENABLED=${HTTPS_ENABLED:-false}
HTTPS_PORT=${HTTPS_PORT:-443}

CERT=/etc/nginx/certs/fullchain.pem
KEY=/etc/nginx/certs/privkey.pem
CONF=/etc/nginx/conf.d/default.conf
SNIP=/etc/nginx/snippets
ROUTES=/etc/nginx/routes

die() { printf 'nginx-entrypoint: ERROR: %s\n' "$*" >&2; exit 1; }

check_host() {
    case "$2" in
        ''|.*|*.|-*|*-|*..*|*[!A-Za-z0-9._-]*) die "invalid $1: $2" ;;
    esac
    [ "${#2}" -le 253 ] || die "$1 too long"
}

check_host TESTING_HOST "$TESTING_HOST"
check_host PRODUCTION_HOST "$PRODUCTION_HOST"
[ "$(printf '%s' "$TESTING_HOST" | tr '[:upper:]' '[:lower:]')" != \
  "$(printf '%s' "$PRODUCTION_HOST" | tr '[:upper:]' '[:lower:]')" ] || die "hosts must be distinct"

case "$(printf '%s' "$HTTPS_ENABLED" | tr '[:upper:]' '[:lower:]')" in
    true)  HTTPS_ENABLED=true ;;
    false) HTTPS_ENABLED=false ;;
    *)     die "HTTPS_ENABLED must be true or false" ;;
esac
case "$HTTPS_PORT" in ''|0*|*[!0-9]*) die "invalid HTTPS_PORT: $HTTPS_PORT" ;; esac
[ "$HTTPS_PORT" -ge 1 ] && [ "$HTTPS_PORT" -le 65535 ] || die "HTTPS_PORT out of range"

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

write_env() {
    e=$1
    {
        cat <<EOF
location = /admin { return 301 /admin/\$is_args\$args; }
location ^~ /admin/ {
    set \$up http://${e}:8889;
    rewrite ^/admin/(.*)\$ /\$1 break;
    proxy_pass \$up;
    include ${SNIP}/proxy.conf;
    proxy_redirect http://\$http_host/ /admin/;
    proxy_redirect https://\$http_host/ /admin/;
    proxy_redirect http://${e}:8889/ /admin/;
    proxy_redirect / /admin/;
    client_max_body_size 100m;
}
include ${ROUTES}/${e}.conf;
EOF
        if [ "$e" = testing ]; then
            printf 'location = /ranking { if ($request_method !~ ^(GET|HEAD)$) { return 403; } return 302 /ranking/testing/$is_args$args; }\n'
            printf 'location = /ranking/ { if ($request_method !~ ^(GET|HEAD)$) { return 403; } return 302 /ranking/testing/$is_args$args; }\n'
        else
            printf 'location = /ranking { if ($request_method !~ ^(GET|HEAD)$) { return 403; } return 404; }\n'
        fi
        cat <<EOF
location ^~ /ranking/ { if (\$request_method !~ ^(GET|HEAD)\$) { return 403; } return 404; }
location / {
    set \$up http://${e}:8888;
    proxy_pass \$up;
    include ${SNIP}/proxy.conf;
    client_max_body_size 50m;
}
EOF
    } > "$SNIP/${e}.conf"
}

render_routes() {
    e=$1 out=$2
    : > "$out"
    [ -d "/routes/$e" ] || return 0
    for f in "/routes/$e"/*; do
        [ -f "$f" ] && [ ! -L "$f" ] || continue
        n=${f##*/}
        case "$n" in ''|*[!A-Za-z0-9_-]*) continue ;; esac
        [ "${#n}" -le 128 ] || continue
        sz=$(wc -c < "$f" 2>/dev/null | tr -d ' ') || continue
        case "$sz" in 5) ;; 6) [ "$(wc -l < "$f" | tr -d ' ')" -eq 1 ] || continue ;; *) continue ;; esac
        p=$(cat "$f" 2>/dev/null) || continue
        case "$p" in [1-9][0-9][0-9][0-9][0-9]) ;; *) continue ;; esac
        [ "$p" -ge 10001 ] && [ "$p" -le 65535 ] || continue
        cat >> "$out" <<EOF
location = /ranking/${n} { if (\$request_method !~ ^(GET|HEAD)\$) { return 403; } return 301 /ranking/${n}/\$is_args\$args; }
location ^~ /ranking/${n}/ {
    limit_except GET HEAD { deny all; }
    set \$up http://${e}:${p};
    rewrite ^/ranking/${n}/(.*)\$ /\$1 break;
    proxy_pass \$up;
    include ${SNIP}/proxy.conf;
    proxy_set_header Authorization "";
    proxy_redirect http://\$http_host/ /ranking/${n}/;
    proxy_redirect https://\$http_host/ /ranking/${n}/;
    proxy_redirect http://${e}:${p}/ /ranking/${n}/;
    proxy_redirect / /ranking/${n}/;
    proxy_buffering off;
    proxy_cache off;
    proxy_read_timeout 3600s;
}
EOF
    done
}

sync_routes() {
    changed=0
    for e in testing production; do
        render_routes "$e" "$ROUTES/.${e}.new"
        [ -f "$ROUTES/${e}.conf" ] && cmp -s "$ROUTES/.${e}.new" "$ROUTES/${e}.conf" || changed=1
    done
    [ "$changed" -eq 1 ] || { rm -f "$ROUTES"/.*.new; return 0; }
    for e in testing production; do
        [ -f "$ROUTES/${e}.conf" ] && cp "$ROUTES/${e}.conf" "$ROUTES/.${e}.bak" || rm -f "$ROUTES/.${e}.bak"
        mv -f "$ROUTES/.${e}.new" "$ROUTES/${e}.conf"
    done
    if [ "$1" = reload ] && { ! nginx -t -q 2>/dev/null || ! nginx -s reload; }; then
        for e in testing production; do
            [ -f "$ROUTES/.${e}.bak" ] && mv -f "$ROUTES/.${e}.bak" "$ROUTES/${e}.conf" || : > "$ROUTES/${e}.conf"
        done
        return 1
    fi
    rm -f "$ROUTES"/.*.bak
}

write_env testing
write_env production
sync_routes init

{
    cat <<'EOF'
server_tokens off;
absolute_redirect off;
server_names_hash_bucket_size 512;
resolver 127.0.0.11 valid=5s ipv6=off;
resolver_timeout 5s;
EOF
    if [ "$HTTPS_ENABLED" = true ]; then
        suf=""; [ "$HTTPS_PORT" != 443 ] && suf=":${HTTPS_PORT}"
        cat <<EOF
ssl_protocols TLSv1.2 TLSv1.3;
ssl_session_cache shared:SSL:10m;
ssl_session_timeout 10m;
ssl_session_tickets off;
server { listen 80 default_server; server_name _; return 404; }
server { listen 80; server_name ${TESTING_HOST}; return 301 https://${TESTING_HOST}${suf}\$request_uri; }
server { listen 80; server_name ${PRODUCTION_HOST}; return 301 https://${PRODUCTION_HOST}${suf}\$request_uri; }
server { listen 8080 default_server; server_name _; return 301 https://${TESTING_HOST}${suf}\$request_uri; }
server { listen 8081 default_server; server_name _; return 301 https://${PRODUCTION_HOST}${suf}\$request_uri; }
server { listen 443 ssl default_server; http2 on; server_name _; ssl_certificate ${CERT}; ssl_certificate_key ${KEY}; return 404; }
server { listen 443 ssl; http2 on; server_name ${TESTING_HOST}; ssl_certificate ${CERT}; ssl_certificate_key ${KEY}; include ${SNIP}/testing.conf; }
server { listen 443 ssl; http2 on; server_name ${PRODUCTION_HOST}; ssl_certificate ${CERT}; ssl_certificate_key ${KEY}; include ${SNIP}/production.conf; }
EOF
    else
        cat <<EOF
server { listen 80 default_server; server_name _; return 404; }
server { listen 80; server_name ${TESTING_HOST}; include ${SNIP}/testing.conf; }
server { listen 80; server_name ${PRODUCTION_HOST}; include ${SNIP}/production.conf; }
server { listen 8080 default_server; server_name _; include ${SNIP}/testing.conf; }
server { listen 8081 default_server; server_name _; include ${SNIP}/production.conf; }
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
