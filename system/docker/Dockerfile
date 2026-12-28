FROM ubuntu:26.10 AS tools
ENV LANG=C.UTF-8
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends build-essential python3 python3-yaml git ca-certificates unzip zip curl && rm -rf /var/lib/apt/lists/*
FROM tools AS build
ARG TMT_REV=36ca7b8d8471e1337c26fe1a8e321fec3e6c0e6a
RUN mkdir /opt/tmt && curl -fsSL --retry 3 https://codeload.github.com/Task-Management-Tools/tmt-cli/tar.gz/$TMT_REV | tar xz --strip-components=1 -C /opt/tmt && printf '#!/bin/sh\nexec /usr/bin/python3 /opt/tmt/tmt.py "$@"\n' >/usr/local/bin/tmt && chmod +x /usr/local/bin/tmt && tmt --help
LABEL org.cst.tmt-revision=$TMT_REV

FROM tools AS cms
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3-venv python3-dev libpq-dev libffi-dev libyaml-dev libcap-dev libsystemd-dev pkg-config postgresql-client shared-mime-info asciidoc-base xsltproc docbook-xsl && rm -rf /var/lib/apt/lists/*
RUN apt-get update && apt-get install -y --no-install-recommends libseccomp-dev && rm -rf /var/lib/apt/lists/*
ARG ISOLATE_REV=c05c3df72c98fd12c6c9a29a6ef1dc3262658831
RUN mkdir /tmp/iso && curl -fsSL --retry 3 https://codeload.github.com/ioi/isolate/tar.gz/$ISOLATE_REV | tar xz --strip-components=1 -C /tmp/iso && cd /tmp/iso && make -j4 install && rm -rf /tmp/iso
ARG CMS_REV=d7649966f4a7a985ad5ff5d291ddba81927c2bc0
WORKDIR /opt/cms
RUN curl -fsSL --retry 3 https://codeload.github.com/cms-dev/cms/tar.gz/$CMS_REV | tar xz --strip-components=1 && sed '/^#/!s/20/23/g' cms/grading/languages/cpp20_gpp.py >cms/grading/languages/cpp23_gpp.py
RUN sed -i '/Cpp20Gpp/{h;s/20/23/g;p;x;}' setup.py
ENV PATH="/opt/venv/bin:$PATH"
RUN python3 -m venv /opt/venv && pip install -c constraints.txt . pyyaml tomlkit
RUN useradd -m -u 2000 cmsuser && useradd -m isolate && mkdir -p /state /run/isolate/locks && chown cmsuser /state && sed -i 's|^cg_root .*|cg_root = /sys/fs/cgroup|' /usr/local/etc/isolate
WORKDIR /home/cmsuser
ENV CMS_CONFIG=/tmp/cms.toml
CMD ["bash", "/opt/runtime/start.sh"]
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends default-jdk-headless rustc ghc && rm -rf /var/lib/apt/lists/*
# ScoringService notifies only proxy shard zero. Independent contest proxies
# instead reconcile scores using the built-in sweep, with a shorter interval.
RUN sed -i 's/self.start_sweeper(347.0)/self.start_sweeper(10.0)/' /opt/venv/lib/python*/site-packages/cms/service/ProxyService.py
# GHC 9.10 starts an RTS ticker thread even when Java is not enabled.
RUN sed -i '/^    def name(self):/i\    def requires_multithreading(self):\n        return True\n\n    @property' /opt/venv/lib/python*/site-packages/cms/grading/languages/haskell_ghc.py
