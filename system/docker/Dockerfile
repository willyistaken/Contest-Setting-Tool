# Version pins (upstream commit SHAs).
#
# CMS_REV: cms-dev/cms development snapshot, version 1.6.dev0 (pyproject.toml).
#   The files in patches/ are written against exactly this revision. Changing it
#   requires every patch to still apply, plus a full contest rehearsal.
# ISOLATE_REV: ioi/isolate, the sandbox.
# TMT_REV: Task-Management-Tools/tmt-cli. Scripts read this line to check that
#   the cst-build image and local TMT match, so keep the `ARG TMT_REV=` form.
# APT_SNAPSHOT: snapshot.ubuntu.com time (UTC, past) for every Ubuntu package.
#   Bumping it, or the base image digest below, changes the compilers: do it
#   between contests and re-run the verification.
ARG CMS_REV=d7649966f4a7a985ad5ff5d291ddba81927c2bc0
ARG ISOLATE_REV=c05c3df72c98fd12c6c9a29a6ef1dc3262658831
ARG TMT_REV=36ca7b8d8471e1337c26fe1a8e321fec3e6c0e6a
ARG APT_SNAPSHOT=20261228T000000Z

FROM ubuntu:26.10@sha256:29ac5e68db830ab61b7d77c1ffdb78c73f0631de88a5d77bf4399868f64f38dd AS tools
ENV LANG=C.UTF-8
# Replace the live archive with the snapshot, so later stages have nothing to
# fall back to. The service answers a future time with today's packages, so
# reject one. Error-Mode makes a failed `apt-get update` stop the build. The
# base image has no CA certificates yet, so the first install skips the TLS
# check; apt still verifies the archive signatures.
ARG APT_SNAPSHOT
RUN set -e; \
    echo "$APT_SNAPSHOT" | grep -Eqx '[0-9]{8}T[0-9]{6}Z'; \
    [ "$APT_SNAPSHOT" \< "$(date -u +%Y%m%dT%H%M%SZ)" ]; \
    url=https://snapshot.ubuntu.com/ubuntu/$APT_SNAPSHOT/; \
    sed -i "s|^URIs: .*|URIs: $url|" /etc/apt/sources.list.d/ubuntu.sources; \
    echo 'APT::Update::Error-Mode "any";' >/etc/apt/apt.conf.d/50snapshot; \
    tls='-o Acquire::https::Verify-Peer=false -o Acquire::https::Verify-Host=false'; \
    apt-get $tls update; \
    uris=$(apt-get indextargets --format '$(URI)'); \
    [ -n "$uris" ]; \
    if echo "$uris" | grep -v "^$url"; then echo 'apt source outside the snapshot' >&2; exit 1; fi; \
    DEBIAN_FRONTEND=noninteractive apt-get $tls install -y --no-install-recommends ca-certificates; \
    rm -rf /var/lib/apt/lists/*
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends build-essential python3 python3-yaml git ca-certificates unzip zip curl && rm -rf /var/lib/apt/lists/*
FROM tools AS build
ARG TMT_REV
RUN mkdir /opt/tmt && curl -fsSL --retry 3 https://codeload.github.com/Task-Management-Tools/tmt-cli/tar.gz/$TMT_REV | tar xz --strip-components=1 -C /opt/tmt && printf '#!/bin/sh\nexec /usr/bin/python3 /opt/tmt/tmt.py "$@"\n' >/usr/local/bin/tmt && chmod +x /usr/local/bin/tmt && tmt --help
LABEL org.cst.tmt-revision=$TMT_REV

FROM tools AS cms
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3-venv python3-dev libpq-dev libffi-dev libyaml-dev libcap-dev libsystemd-dev pkg-config postgresql-client shared-mime-info asciidoc-base xsltproc docbook-xsl && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends libseccomp-dev && rm -rf /var/lib/apt/lists/*
ARG ISOLATE_REV
RUN mkdir /tmp/iso && curl -fsSL --retry 3 https://codeload.github.com/ioi/isolate/tar.gz/$ISOLATE_REV | tar xz --strip-components=1 -C /tmp/iso && cd /tmp/iso && make -j4 install && rm -rf /tmp/iso
ARG CMS_REV
WORKDIR /opt/cms
RUN curl -fsSL --retry 3 https://codeload.github.com/cms-dev/cms/tar.gz/$CMS_REV | tar xz --strip-components=1
# Local changes to CMS; each patch's header says why. Any hunk that does not
# apply exactly (offsets allowed, no fuzz) stops the build.
COPY patches/ /tmp/patches/
RUN for p in /tmp/patches/*.patch; do echo "Applying ${p##*/}"; patch -p1 --forward --batch --fuzz=0 --no-backup-if-mismatch <"$p" || exit 1; done && rm -rf /tmp/patches
ENV PATH="/opt/venv/bin:$PATH"
RUN python3 -m venv /opt/venv && pip install -c constraints.txt . pyyaml tomlkit
RUN useradd -m -u 2000 cmsuser && useradd -m isolate && mkdir -p /state /run/isolate/locks && chown cmsuser /state && sed -i 's|^cg_root .*|cg_root = /sys/fs/cgroup|' /usr/local/etc/isolate
WORKDIR /home/cmsuser
ENV CMS_CONFIG=/tmp/cms.toml
CMD ["bash", "/opt/runtime/start.sh"]
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends default-jdk-headless rustc ghc && rm -rf /var/lib/apt/lists/*
# `cst-toolchain` prints what judges here, to compare across machines.
ENV CST_CMS_REV=$CMS_REV CST_ISOLATE_REV=$ISOLATE_REV
COPY cst-toolchain /usr/local/bin/
