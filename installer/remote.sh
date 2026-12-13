set -eu
export LD_LIBRARY_PATH=/opt/sys/lib:/lib:/usr/lib
root=/var/opt/hmi/data/rw
plugin=$root/Plugins/NbtXDrive
backup=$root/NbtXDrive-installer-backup
stage=$root/NbtXDrive-installer-stage
tmp=/fs/ram3/nbt-xdrive-installer
case "$1" in
logs)
    for name in check.log switch.log switch.prev.log; do
        file=/fs/ram3/nbt-xdrive-$name
        printf '\n=== %s ===\n' "$name"
        if test -f "$file"; then tail -c 65536 "$file"; else echo '(missing)'; fi
    done
    exit 0 ;;
esac
mkdir "$tmp" || exit 1
trap 'rm -rf /fs/ram3/nbt-xdrive-installer' EXIT
if test "$1" = rollback; then
    test -d "$backup" && test -d "$plugin" && test ! -e "$stage"
    mv "$plugin" "$stage"
    if mv "$backup" "$plugin"; then
        mv "$stage" "$backup"
        echo 'Previous plugin restored. Restart iDrive.'
    else
        mv "$stage" "$plugin"
        exit 1
    fi
    exit 0
fi
if test "$1" = uninstall; then
    test ! -e "$stage"
    rm -rf "$plugin" "$backup"
    echo 'Plugin and installer backup removed. Restart iDrive.'
    exit 0
fi
cd "$tmp"
cat > payload.tar
tar -xf payload.tar
cd NbtXDrive
chmod 755 libNbtXDrive.so nbt_xdrive_check nbt_xdrive_switch
chmod 644 NbtXDrive.xml NbtXDrive.manifest NbtXDrive_ALL_Texts.zip NbtXDrive_ALL_Images.zip
./nbt_xdrive_check > "$tmp/check.txt" 2>&1 || true
grep -E '^XDRIVE (DSC|LMV|EGS) [[:xdigit:]]{6}$' "$tmp/check.txt" || true
for ecu in DSC LMV EGS; do
    if ! grep -Eq "^XDRIVE $ecu [[:xdigit:]]{6}$" "$tmp/check.txt"; then
        echo 'Identification incomplete. Installation blocked.'
        exit 2
    fi
done
if grep -qx 'XDRIVE DSC 0F1BD0' "$tmp/check.txt" &&
   grep -qx 'XDRIVE LMV 0F1480' "$tmp/check.txt" &&
   grep -qx 'XDRIVE EGS 0F14B0' "$tmp/check.txt"; then
    echo 'ECU IDs match the tested F15 configuration.'
else
    echo 'This ECU combination has not been tested. Proceed at your own risk.'
    test "$1" = install-confirmed || exit 3
fi
case "$1" in install|install-confirmed) ;; *) exit 0 ;; esac
test -d "$root/Plugins" && test ! -e "$stage"
mkdir "$stage"
cp -p libNbtXDrive.so nbt_xdrive_check nbt_xdrive_switch NbtXDrive.xml NbtXDrive.manifest NbtXDrive_ALL_Texts.zip NbtXDrive_ALL_Images.zip "$stage/"
if test -e "$plugin"; then
    test ! -e "$backup" || mv "$backup" "$tmp/older-backup"
    mv "$plugin" "$backup"
fi
if ! mv "$stage" "$plugin"; then
    if test -d "$backup" && test ! -e "$plugin"; then mv "$backup" "$plugin"; fi
    exit 1
fi
echo 'Installed. Restart iDrive.'
