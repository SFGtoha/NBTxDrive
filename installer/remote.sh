set -eu
export LD_LIBRARY_PATH=/opt/sys/lib:/lib:/usr/lib
root=/var/opt/hmi/data/rw
plugin=$root/Plugins/NbtXDrive
legacy_backup=$root/NbtXDrive-installer-backup
previous=$root/NbtXDrive-installer-previous
stage=$root/NbtXDrive-installer-stage
tmp=/fs/ram3/nbt-xdrive-installer
plugins_error() {
    if test -L "$root"; then echo PLUGINS_INVALID
    elif ! test -d "$root" || ! test -x "$root"; then echo PLUGINS_DENIED
    elif test -L "$root/Plugins"; then echo PLUGINS_INVALID
    elif ! test -e "$root/Plugins"; then echo PLUGINS_UNAVAILABLE
    elif ! test -d "$root/Plugins"; then echo PLUGINS_INVALID
    elif ! test -r "$root/Plugins" || ! test -x "$root/Plugins"; then echo PLUGINS_DENIED
    elif ! test -w "$root/Plugins"; then echo PLUGINS_READONLY
    fi
}
# Inspect the actual installed manifest set, not just a list of known apps.
# Only this exact manifest is ours; other uses of the same ID are conflicts.
# A bounded conservative scan recognises the ordinary NBT manifest format. If a
# file/path is unreadable or ambiguous, do not claim the ID is free.
scan_etch() {
    scan_root=$root/Plugins
    if test -L "$root" || ! test -d "$root" || ! test -r "$root" || ! test -x "$root"; then echo 'ETCH_UNKNOWN'; return 1; fi
    if test -L "$scan_root"; then echo 'ETCH_UNKNOWN'; return 1; fi
    if ! test -e "$scan_root"; then echo 'ETCH_CLEAR 214'; return 0; fi
    if ! test -d "$scan_root" || ! test -r "$scan_root" || ! test -x "$scan_root"; then echo 'ETCH_UNKNOWN'; return 1; fi
    if ! find "$scan_root" \( -name '*.manifest' -o -type l \) -print > "$tmp/manifests"; then echo 'ETCH_UNKNOWN'; return 1; fi
    scan_count=0
    scan_bad=0
    while IFS= read -r manifest; do
        scan_count=$((scan_count + 1))
        if test "$scan_count" -gt 256; then echo 'ETCH_UNKNOWN'; return 1; fi
        case "$manifest" in "$scan_root"/*) ;; *) echo 'ETCH_UNKNOWN'; return 1 ;; esac
        if test -L "$manifest"; then
            case "$manifest" in *.manifest) echo 'ETCH_UNKNOWN'; scan_bad=1 ;; *)
                if test -d "$manifest" || ! test -e "$manifest"; then echo 'ETCH_UNKNOWN'; scan_bad=1; fi ;;
            esac
            continue
        fi
        if ! test -f "$manifest" || ! test -r "$manifest"; then echo 'ETCH_UNKNOWN'; scan_bad=1; continue; fi
        if test "$manifest" = "$plugin/NbtXDrive.manifest" && "$compare" NbtXDrive.manifest "$manifest" >/dev/null 2>&1; then continue; fi
        amount=$(wc -c < "$manifest") || { echo 'ETCH_UNKNOWN'; scan_bad=1; continue; }
        if ! test "$amount" -gt 0 || ! test "$amount" -le 65536; then echo 'ETCH_UNKNOWN'; scan_bad=1; continue; fi
        content=$(tr -d '[:space:]' < "$manifest") || { echo 'ETCH_UNKNOWN'; scan_bad=1; continue; }
        # Do not interpret DTD/entity declarations, namespaces or unusual ID
        # syntax as proof that an occupied identifier is free.
        case "$content" in *'<!DOCTYPE'*|*'<!ENTITY'*|*'<plugin:'*|*'<id:'*) echo 'ETCH_UNKNOWN'; scan_bad=1; continue ;; esac
        case "$content" in *'<plugin>'*'</plugin>'*) ;; *) echo 'ETCH_UNKNOWN'; scan_bad=1; continue ;; esac
        if printf '%s\n' "$content" | grep -Eq '<id>(0*214|0[xX]0*[dD]6)</id>'; then
            owner=${manifest#"$scan_root/"}; owner=${owner%%/*}
            case "$owner" in ''|*[!A-Za-z0-9._-]*) owner=unknown ;; esac
            printf 'ETCH_CONFLICT 214 %s\n' "$owner"; scan_bad=1; continue
        fi
        # Every ID element in the recognised manifest must be a plain number.
        # POSIX sed strips the known forms; anything left is not safely parsed.
        remainder=$(printf '%s\n' "$content" | sed -e 's/<id>[0-9][0-9]*<\/id>//g' -e 's/<id>0[xX][0-9A-Fa-f][0-9A-Fa-f]*<\/id>//g') || { echo 'ETCH_UNKNOWN'; scan_bad=1; continue; }
        case "$remainder" in *'<id'*|*'</id>'*) echo 'ETCH_UNKNOWN'; scan_bad=1; continue ;; esac
        connectors=$content
        while :; do
            case "$connectors" in *'<pluginAppConnector>'*) ;; *) break ;; esac
            connectors=${connectors#*'<pluginAppConnector>'}
            case "$connectors" in *'</pluginAppConnector>'*) ;; *) echo 'ETCH_UNKNOWN'; scan_bad=1; break ;; esac
            connector=${connectors%%'</pluginAppConnector>'*}
            connectors=${connectors#*'</pluginAppConnector>'}
            case "$connector" in *'<type>Etch</type>'*)
                case "$connector" in *'<id>'*'</id>'*)
                    tail=${connector#*'</id>'}
                    case "$tail" in *'<id>'*) echo 'ETCH_UNKNOWN'; scan_bad=1 ;; esac ;;
                *) echo 'ETCH_UNKNOWN'; scan_bad=1 ;; esac ;;
            esac
        done
        case "$connectors" in *'<pluginAppConnector'*|*'</pluginAppConnector>'*) echo 'ETCH_UNKNOWN'; scan_bad=1 ;; esac
    done < "$tmp/manifests"
    if test "$scan_bad" = 0; then echo 'ETCH_CLEAR 214'; return 0; fi
    return 1
}
case "$1" in
version)
    problem=$(plugins_error)
    if test -n "$problem"; then echo "$problem"
    elif ! test -d "$plugin"; then echo ABSENT
    elif test -r "$plugin/NbtXDrive.xml"; then grep 'NBTxDrive v' "$plugin/NbtXDrive.xml" || echo UNKNOWN
    else echo UNKNOWN; fi
    exit 0 ;;
reboot)
    mkdir "$tmp" || { echo "Installer busy. If interrupted, restart iDrive and retry."; exit 1; }
    trap 'rm -rf /fs/ram3/nbt-xdrive-installer' EXIT
    cat > "$tmp/nbt_reset"
    chmod 700 "$tmp/nbt_reset"
    cd "$tmp"
    ./nbt_reset -n
    ./nbt_reset
    exit 0 ;;
logs)
    for name in check.log switch.log switch.log.1 switch.log.2 switch.log.3 switch.log.4 switch.log.5 switch.log.6 switch.log.7 switch.log.8 switch.log.9 switch.log.failed check.log.failed switch.prev.log; do
        file=/fs/ram3/nbt-xdrive-$name
        case "$name" in check.log|switch.log) ;; *) test -f "$file" || continue ;; esac
        echo
        echo "=== $name ==="
        if test -f "$file"; then tail -c 65536 "$file"; else echo '(missing)'; fi
    done
    echo
    echo "=== live diagnostic snapshot (read only) ==="
    if ! mkdir "$tmp"; then
        echo '(snapshot unavailable: installer busy)'
        exit 0
    fi
    trap 'rm -rf "$tmp"' EXIT
    if ! cat > "$tmp/snapshot" || ! chmod 700 "$tmp/snapshot"; then
        echo '(snapshot unavailable: upload failed)'
        exit 0
    fi
    result=0
    "$tmp/snapshot" --snapshot || result=$?
    if test "$result" != 0; then echo "(snapshot incomplete: exit $result)"; fi
    exit 0 ;;
esac
mkdir "$tmp" || { echo "Installer busy. If interrupted, restart iDrive and retry."; exit 1; }
trap 'rm -rf /fs/ram3/nbt-xdrive-installer' EXIT
if test "$1" = uninstall; then
    if test -e "$previous"; then echo 'Unfinished update. Previous files retained. Do not uninstall.'; exit 6; fi
    rm -rf "$stage"
    rm -rf "$plugin" "$legacy_backup"
    echo 'Plugin removed. Restart iDrive.'
    exit 0
fi
cd "$tmp"
cat > payload.tar
tar -xf payload.tar
cd NbtXDrive
chmod 755 libNbtXDrive.so nbt_xdrive_check nbt_xdrive_switch
chmod 644 NbtXDrive.xml NbtXDrive.manifest NbtXDrive_ALL_Texts.zip NbtXDrive_ALL_Images.zip
files="libNbtXDrive.so nbt_xdrive_check nbt_xdrive_switch NbtXDrive.xml NbtXDrive.manifest NbtXDrive_ALL_Texts.zip NbtXDrive_ALL_Images.zip"
compare=cmp
if test -f ../nbt_compare; then
    chmod 700 ../nbt_compare
    compare=../nbt_compare
fi
verify() {
    failed=0
    for name in $files; do
        path=$1/$name
        if test -L "$path" || ! test -f "$path"; then
            echo "MISSING: $name"
            failed=1
        elif ! "$compare" "$name" "$path" >/dev/null; then
            echo "DIFF: $name"
            failed=1
        else
            case "$name" in
                lib*|nbt_*) if ! test -x "$path"; then echo "PERMISSIONS: $name"; failed=1; fi ;;
            esac
        fi
    done
    test "$failed" = 0
}
if test "$1" = verify; then
    if test -e "$previous"; then echo 'Unfinished update. Previous files retained. Do not uninstall.'; fi
    if test -L "$plugin" || ! test -d "$plugin"; then echo 'Plugin directory unavailable.'; exit 5; fi
    "$compare" NbtXDrive.xml NbtXDrive.xml || exit 7
    if verify "$plugin"; then echo 'All seven files match this installer.'; exit 0; fi
    echo 'Files differ from this installer. Check the versions.'
    exit 5
fi
case "$1" in
check) scan_etch || true ;;
install*|update*)
    scan_problem=$(plugins_error)
    case "$scan_problem" in ''|PLUGINS_UNAVAILABLE)
        if ! scan_etch; then echo 'Plugin ID check failed. Installation stopped.'; exit 4; fi ;;
    *) echo 'ETCH_UNKNOWN' ;; esac
    echo 'STEP identify' ;;
esac
result=0
./nbt_xdrive_check > "$tmp/check.txt" 2>&1 || result=$?
grep -E '^XDRIVE (DSC|LMV|EGS|EME) [[:xdigit:]]{6}$' "$tmp/check.txt" || true
grep -E '^XDRIVE GEARBOX (Automatic|Manual candidate|Unknown)$' "$tmp/check.txt" || true
if test "$result" = 0 && grep -qx 'XDRIVE STATUS Verified' "$tmp/check.txt"; then
    echo 'XDRIVE STATUS Verified'
    grep -E '^XDRIVE (DSC_LMV_FUNCTION|QUALIFIER) [[:xdigit:]]{2}$' "$tmp/check.txt" || true
elif test "$result" = 0 && grep -qx 'XDRIVE STATUS Diagnostic only' "$tmp/check.txt"; then
    echo 'XDRIVE STATUS Diagnostic only'
    echo 'Switching is blocked. Installation is for diagnostics only.'
    case "$1" in install-confirmed|update-confirmed) ;; *) exit 3 ;; esac
else
    echo 'XDRIVE STATUS Identification failed'
    echo 'Identification incomplete. Installation blocked.'
    exit 2
fi
case "$1" in install|install-confirmed|update|update-confirmed) ;; *) exit 0 ;; esac
plugins_problem=$(plugins_error)
if test "$plugins_problem" = PLUGINS_UNAVAILABLE; then
    case "$1" in install|install-confirmed)
        test -d "$root" && test -r "$root" && test -x "$root" && test -w "$root" || exit 5
        for path in "$stage" "$previous" "$legacy_backup"; do
            test -e "$path" || test -L "$path" || continue
            echo 'Installer path conflict.'; exit 4
        done
        mkdir "$root/Plugins" || exit 5 ;;
    esac
    plugins_problem=$(plugins_error)
fi
if test -n "$plugins_problem"; then
    echo 'NBT Plugins folder unavailable. Installation did not start. Check the HMI plugin directory.'
    exit 5
fi
echo "STEP inspect"
if test -L "$plugin" || test -L "$previous" || test -L "$stage"; then
    echo 'Unsafe plugin path. No replacement performed.'
    exit 4
fi
if test -e "$previous"; then
    test -d "$previous" || exit 4
    if ! test -e "$plugin"; then
        mv "$previous" "$plugin"
        echo 'Previous installation restored. Check the version and retry.'
        exit 6
    fi
    if verify "$plugin"; then
        rm -rf "$previous"
        echo 'Installation verified. Restart iDrive.'
        exit 0
    fi
    echo 'Unfinished update. Previous files retained. Do not uninstall.'
    exit 6
fi

case "$1" in
update|update-confirmed)
    test -d "$plugin" || exit 4
    # Compare the version observed by the GUI again while holding the lock.
    current=$(grep 'NBTxDrive v' "$plugin/NbtXDrive.xml" 2>/dev/null || true)
    case "$current" in
        *"NBTxDrive $2\""*) ;;
        "") test -z "$2" || exit 4 ;;
        *) echo 'Installation changed. Check again.'; exit 4 ;;
    esac
    # Never discard unrecognised files, directories or links.
    for entry in "$plugin"/* "$plugin"/.[!.]* "$plugin"/..?*; do
        if test -L "$entry"; then echo 'Unsafe plugin path. No replacement performed.'; exit 4; fi
        test -e "$entry" || continue
        known=no
        for name in $files; do
            if test "$entry" = "$plugin/$name" && test -f "$entry"; then known=yes; fi
        done
        case "$known" in
            yes) ;;
            *) echo 'Unexpected files in plugin directory. Update stopped.'; exit 4 ;;
        esac
    done
    if verify "$plugin" >/dev/null; then
        echo 'Already installed. All seven files match.'
        exit 0
    fi ;;
*)
    if test -e "$plugin"; then echo 'Installation changed. Check again.'; exit 4; fi ;;
esac

# Only the installer owns these two sibling paths. Keep the old directory
# until the staged files also pass verification at their final location.
rm -rf "$stage"
echo "STEP stage"
mkdir "$stage"
trap 'rm -rf "$stage" "$tmp"' EXIT
cp -p $files "$stage/"
echo "STEP verify"
verify "$stage" || exit 5
# Repeat immediately before modifying the installed plugin. Other installers
# do not share this lock; no claim of a globally atomic cross-app reservation.
if ! scan_etch; then echo 'Plugin ID changed. Installation stopped.'; exit 4; fi
# Finish the short rename sequence even if the SSH session goes away.
echo 'STEP commit'
trap '' HUP INT TERM
if test -d "$plugin"; then mv "$plugin" "$previous"; fi
if mv "$stage" "$plugin" && verify "$plugin"; then
    rm -rf "$previous"
    echo 'Installation verified. Restart iDrive.'
    exit 0
fi
if test -e "$plugin"; then mv "$plugin" "$stage" || exit 6; fi
if test -d "$previous"; then
    mv "$previous" "$plugin"
    echo 'Update failed. Previous installation restored.'
else
    echo 'Installation failed. No plugin installed.'
fi
exit 5
