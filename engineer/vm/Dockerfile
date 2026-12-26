FROM python:3.12-slim AS shared
RUN sed -i 's@http://@https://@g' /etc/apt/sources.list.d/debian.sources && apt-get -o Acquire::Retries=3 update
ENV DEBIAN_FRONTEND=noninteractive
FROM shared AS tools
RUN apt-get -y --no-install-recommends -o Acquire::Retries=3 install qemu-system-x86 qemu-utils e2fsprogs linux-image-cloud-amd64 initramfs-tools busybox kmod && \
    mkdir /kernel && cp /boot/vmlinuz-* /kernel/vmlinuz && cp /boot/initrd.img-* /kernel/initrd
FROM shared AS guest
RUN apt-get -y --no-install-recommends -o Acquire::Retries=3 install iproute2 procps curl git build-essential python3-websocket python3-pil chromium-headless-shell fonts-liberation fonts-wqy-zenhei unzip sqlite3 php-cli php-sqlite3 php-mbstring php-xml php-curl redis-server postgresql tini kmod busybox-static jq && \
    useradd -m -s /bin/bash pilot && mkdir /work && chown pilot /work && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*
FROM lk-verified/library/node:22-bookworm-slim AS node
FROM tools AS disks
COPY --from=guest / /fs/
COPY --from=node /usr/local/ /fs/usr/local/
COPY --from=tools /lib/modules /fs/usr/lib/modules
COPY --chmod=755 init /fs/lk-init
RUN truncate -s 5G /rootfs && mkfs.ext4 -q -F -d /fs /rootfs && qemu-img convert -O qcow2 -c /rootfs /kernel/base.qcow2 && rm -f /rootfs
FROM tools
COPY --from=disks /kernel/base.qcow2 /kernel/base.qcow2
COPY bridge.py /bridge.py
ENTRYPOINT ["python","-u","/bridge.py"]
