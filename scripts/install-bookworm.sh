#!/bin/bash
# Run on the board after copying a prototype tarball and matching GPU modules.
# Installs an opt-in service; does not enable it, reboot, or flash the kernel.
set -euo pipefail
[[ $(id -u) = 0 ]] || { echo 'Run as root' >&2; exit 1; }
[[ $# = 2 ]] || { echo "Usage: $0 PROTOTYPE.tar.gz GPU_MODULE_DIRECTORY" >&2; exit 2; }
. /etc/os-release
[[ $ID = debian && $VERSION_ID = 12 ]] || { echo 'Expected Debian 12' >&2; exit 1; }
[[ $(uname -m) = aarch64 ]] || exit 1
# The shared Debian base keeps its chip-name hostname.  HisiELEC owns the
# product identity, so override it here instead of rebuilding that base.
hisielec_hostname=HisiELEC
if [[ $(cat /etc/hostname 2>/dev/null) != "$hisielec_hostname" ]]; then
    hostnamectl set-hostname "$hisielec_hostname"
fi
if ! grep -Eq "^127\.0\.1\.1[[:space:]]+$hisielec_hostname([[:space:]]|$)" /etc/hosts; then
    if grep -Eq '^127\.0\.1\.1[[:space:]]' /etc/hosts; then
        sed -i -E "s|^127\.0\.1\.1[[:space:]]+.*|127.0.1.1 $hisielec_hostname|" /etc/hosts
    else
        printf '127.0.1.1 %s\n' "$hisielec_hostname" >> /etc/hosts
    fi
fi
archive=$(realpath "$1")
modules=$(realpath "$2")
script_dir=$(cd -- "$(dirname -- "$0")" && pwd)
[[ -f "$script_dir/../runtime/hisielec.service" ]] || exit 1
[[ -f "$modules/kernel-release.txt" ]] || exit 1
for path in /usr/share/alsa/alsa.conf /usr/share/X11/xkb /usr/share/X11/locale/compose.dir /usr/share/fonts/truetype/wqy/wqy-microhei.ttc; do
    [[ -e "$path" ]] || { echo "Missing runtime data: $path" >&2; exit 1; }
done
for package in libstdc++6 libgcc-s1 libatomic1 libsmbclient libnfs13; do
    [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null || :) = 'install ok installed' ]] || {
        echo "Missing Debian runtime package: $package (use deploy-bookworm.sh --install-deps)" >&2
        exit 1
    }
done
if systemctl is-active --quiet hisielec.service; then
    echo 'Stop hisielec.service before updating' >&2
    exit 1
fi
stage=$(mktemp -d /opt/hisielec-install.XXXXXX)
trap 'rm -rf "$stage"' EXIT
tar xzf "$archive" -C "$stage"
# Old prototype media modules are replaced by the Debian boot service.
rm -rf "$stage/modules"
mkdir "$stage/modules"
cp "$modules/"*.ko "$modules/kernel-release.txt" "$stage/modules/"
cp "$script_dir/../runtime/"{start-kodi.sh,prepare-platform.sh,check-platform.sh,kodi-control,kodi-rpc.py,system-switch-label.py} "$stage/"
chmod 755 "$stage/"{start-kodi.sh,prepare-platform.sh,check-platform.sh,kodi-control}
mkdir -p "$stage/etc/fonts" /var/cache/hisielec /var/lib/hisielec /var/log/hisielec
cat > "$stage/default-userdata/sources.xml" <<'EOF'
<sources>
  <video><default pathversion="1"></default><source><name>TF / USB media</name><path pathversion="1">/mnt/media/</path><allowsharing>false</allowsharing></source></video>
</sources>
EOF
cat > "$stage/etc/fonts/fonts.conf" <<'EOF'
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig><dir>/usr/share/fonts</dir><cachedir>/var/cache/hisielec</cachedir></fontconfig>
EOF
rm -rf -- /opt/hisielec.previous
chown -R root:root "$stage"
if [[ -e /opt/hisielec ]]; then mv /opt/hisielec /opt/hisielec.previous; fi
mv "$stage" /opt/hisielec
install -m644 "$script_dir/../runtime/hisielec.service" /etc/systemd/system/hisielec.service
install -m644 "$script_dir/../runtime/hisielec-display.service" /etc/systemd/system/hisielec-display.service
install -m644 "$script_dir/../runtime/hisielec-power.service" /etc/systemd/system/hisielec-power.service
mkdir -p /etc/systemd/logind.conf.d
install -m644 "$script_dir/../runtime/logind-power-key.conf" /etc/systemd/logind.conf.d/50-hisielec-power.conf
bash "$script_dir/install-network-settings.sh" /opt/hisielec
systemctl daemon-reload
rm -rf -- /opt/hisielec.previous
echo 'Installed /opt/hisielec. Start/enable the service after the matching kernel is running.'
