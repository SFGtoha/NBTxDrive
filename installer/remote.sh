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
# IDs are owned by manifests, never by a folder name alone. All stock and
# writable manifests must be readable before an automatic assignment.
# Retain a previous genuine NBTxDrive ID where possible. New assignments use
# 214 first, then a bounded pool (600..699); never modify another application.
id_number() {
    digits=$1
    radix=10
    case "$digits" in 0[xX]*) radix=16; digits=${digits#??} ;; esac
    test -n "$digits" && test "${#digits}" -le 12 || return 1
    number=0
    while test -n "$digits"; do
        rest=${digits#?}
        digit=${digits%"$rest"}
        case "$digit" in
            [0-9]) value=$digit ;;
            [aA]) value=10 ;; [bB]) value=11 ;; [cC]) value=12 ;;
            [dD]) value=13 ;; [eE]) value=14 ;; [fF]) value=15 ;;
            *) return 1 ;;
        esac
        test "$value" -lt "$radix" || return 1
        number=$((number * radix + value))
        test "$number" -le 999999 || return 1
        digits=$rest
    done
    echo "$number"
}
# Some NBT images ship without wc. The existing find supports byte sizes.
manifest_size_valid() {
    sized_manifest=$(find "$1" -prune -type f -size +0c -size -65537c -print) || return 1
    test "$sized_manifest" = "$1"
}
# Accept only positive identification by comparing a canonical copy of the
# manifest (with its one decimal ID normalised) to the shipped template.
known_own_id() {
    own_path=$1
    test ! -L "$own_path" && test -f "$own_path" && test -r "$own_path" || return 1
    manifest_size_valid "$own_path" || return 1
    own_text=$(tr -d '[:space:]' < "$own_path") || return 1
    case "$own_text" in *'<id>'*'</id>'*) ;; *) return 1 ;; esac
    own_value=${own_text#*'<id>'}; own_value=${own_value%%'</id>'*}
    case "$own_value" in ''|*[!0-9]*) return 1 ;; esac
    own_number=$(id_number "$own_value") || return 1
    case "$own_number" in 214|6[0-9][0-9]) ;; *) return 1 ;; esac
    tr -d '\r' < "$own_path" > "$tmp/own-lf.manifest" || return 1
    sed -e 's/<id>[0-9][0-9]*<\/id>/<id>214<\/id>/' "$tmp/own-lf.manifest" > "$tmp/own-canonical.manifest" || return 1
    "$compare" "$tmp/canonical.manifest" "$tmp/own-canonical.manifest" >/dev/null 2>&1 || return 1
    echo "$own_number"
}
write_own_id() {
    # Work on the temporarily extracted copy only, never the existing plugin.
    case "$1" in 214|6[0-9][0-9]) ;; *) return 1 ;; esac
    sed -e "s/<id>214<\/id>/<id>$1<\/id>/" "$tmp/canonical.manifest" > NbtXDrive.manifest || return 1
    actual=$(known_own_id NbtXDrive.manifest) || return 1
    test "$actual" = "$1"
}
scan_manifest_root() {
    scan_root=$1
    scan_kind=$2
    test ! -L "$scan_root" || return 1
    if ! test -e "$scan_root"; then return 0; fi
    test -d "$scan_root" && test -r "$scan_root" && test -x "$scan_root" || return 1
    find "$scan_root" \( -name '*.manifest' -o -type l \) -print > "$tmp/manifests" || return 1
    while IFS= read -r manifest; do
        scan_count=$((scan_count + 1))
        test "$scan_count" -le 512 || return 1
        case "$manifest" in "$scan_root"/*) ;; *) return 1 ;; esac
        if test -L "$manifest"; then
            case "$manifest" in *.manifest) return 1 ;; *)
                if test -d "$manifest" || ! test -e "$manifest"; then return 1; fi ;;
            esac
            continue
        fi
        test -f "$manifest" && test -r "$manifest" || return 1
        if test "$manifest" = "$plugin/NbtXDrive.manifest"; then
            previous_id=$(known_own_id "$manifest") || return 1
            continue
        fi
        manifest_size_valid "$manifest" || return 1
        # Keep scratch files under the installer RAM directory, even on NBTs without /tmp.
        tr -d '[:space:]' < "$manifest" > "$tmp/etch-content" || return 1
        echo >> "$tmp/etch-content" || return 1
        content=$(cat "$tmp/etch-content") || return 1
        case "$content" in *'<!DOCTYPE'*|*'<!ENTITY'*|*'<plugin:'*|*'<id:'*) return 1 ;; esac
        case "$content" in *'<plugin>'*'</plugin>'*) ;; *) return 1 ;; esac
        owner=${manifest#"$scan_root/"}; owner=${owner%%/*}
        case "$owner" in ''|*[!A-Za-z0-9._-]*) owner=unknown ;; esac
        if test "$scan_kind" = stock; then owner=stock-$owner; fi
        # First record every plain ID conservatively, including nonstandard
        # manifests with an ID outside a connector. This may reserve extra IDs,
        # but cannot silently assign an occupied ID in the recognised format.
        remainder=$(sed -e 's/<id>[0-9][0-9]*<\/id>//g' -e 's/<id>0[xX][0-9A-Fa-f][0-9A-Fa-f]*<\/id>//g' "$tmp/etch-content") || return 1
        case "$remainder" in *'<id'*|*'</id>'*) return 1 ;; esac
        ids=$content
        while :; do
            case "$ids" in *'<id>'*) ;; *) break ;; esac
            ids=${ids#*'<id>'}
            case "$ids" in *'</id>'*) ;; *) return 1 ;; esac
            raw_id=${ids%%'</id>'*}
            ids=${ids#*'</id>'}
            parsed=$(id_number "$raw_id") || return 1
            echo "$parsed $owner" >> "$tmp/etch-occupied" || return 1
        done
        case "$ids" in *'<id'*|*'</id>'*) return 1 ;; esac
        # A connector with a missing ID is not a trustworthy inventory.
        connectors=$content
        while :; do
            case "$connectors" in *'<pluginAppConnector>'*) ;; *) break ;; esac
            connectors=${connectors#*'<pluginAppConnector>'}
            case "$connectors" in *'</pluginAppConnector>'*) ;; *) return 1 ;; esac
            connector=${connectors%%'</pluginAppConnector>'*}
            connectors=${connectors#*'</pluginAppConnector>'}
            case "$connector" in *'<type>Etch</type>'*)
                case "$connector" in *'<id>'*'</id>'*)
                    tail=${connector#*'</id>'}; case "$tail" in *'<id>'*) return 1 ;; esac ;;
                *) return 1 ;; esac ;;
            esac
        done
        case "$connectors" in *'<pluginAppConnector'*|*'</pluginAppConnector>'*) return 1 ;; esac
    done < "$tmp/manifests"
    return 0
}
id_free() {
    if grep -q "^$1 " "$tmp/etch-occupied"; then return 1; else result=$?; fi
    test "$result" = 1
}
scan_etch() {
    selected_id=
    previous_id=
    scan_count=0
    : > "$tmp/etch-occupied" || { echo 'ETCH_UNKNOWN'; return 1; }
    if test -L "$root" || ! test -d "$root" || ! test -r "$root" || ! test -x "$root"; then echo 'ETCH_UNKNOWN'; return 1; fi
    if ! scan_manifest_root "$root/Plugins" custom ||
       ! scan_manifest_root /opt/hmi/data/ro/Plugins stock ||
       ! scan_manifest_root /opt/hmi/data/ro/app/hmisettings/Plugins stock; then
        echo 'ETCH_UNKNOWN'; return 1
    fi
    # Report conflicts for the default and our current ID, not arbitrary IDs.
    while IFS=' ' read -r occupied owner; do
        if test "$occupied" = 214 || { test -n "$previous_id" && test "$occupied" = "$previous_id"; }; then
            echo "ETCH_CONFLICT $occupied $owner"
        fi
    done < "$tmp/etch-occupied"
    if test -n "$previous_id" && id_free "$previous_id"; then selected_id=$previous_id
    elif id_free 214; then selected_id=214
    else
        candidate=600
        while test "$candidate" -le 699; do
            if id_free "$candidate"; then selected_id=$candidate; break; fi
            candidate=$((candidate + 1))
        done
    fi
    if test -z "$selected_id"; then echo 'ETCH_UNKNOWN'; return 1; fi
    echo "ETCH_SELECTED $selected_id"
    if test "$selected_id" = 214; then echo 'ETCH_CLEAR 214'; fi
    return 0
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
tr -d '\r' < NbtXDrive.manifest > "$tmp/canonical.manifest"
verify() {
    failed=0
    for name in $files; do
        path=$1/$name
        if test -L "$path" || ! test -f "$path"; then
            echo "MISSING: $name"
            failed=1
        elif test "$name" = NbtXDrive.manifest; then
            expected_manifest_id=$(known_own_id NbtXDrive.manifest) || { echo "DIFF: $name"; failed=1; continue; }
            actual_manifest_id=$(known_own_id "$path") || { echo "DIFF: $name"; failed=1; continue; }
            if test "$expected_manifest_id" != "$actual_manifest_id"; then echo "DIFF: $name"; failed=1; fi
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
    own=$(known_own_id "$plugin/NbtXDrive.manifest") || { echo 'ETCH_UNKNOWN'; exit 5; }
    write_own_id "$own" || exit 5
    echo "ETCH_SELECTED $own"
    if verify "$plugin"; then echo 'All seven files match this installer.'; exit 0; fi
    echo 'Files differ from this installer. Check the versions.'
    exit 5
fi
case "$1" in
check) scan_etch || true ;;
install*|update*)
    scan_problem=$(plugins_error)
    case "$scan_problem" in ''|PLUGINS_UNAVAILABLE)
        if ! scan_etch; then echo 'Plugin ID check failed. Installation stopped.'; exit 4; fi
        planned_id=$selected_id ;;
    *) echo 'ETCH_UNKNOWN' ;; esac
    echo 'STEP identify' ;;
esac
result=0
./nbt_xdrive_check > "$tmp/check.txt" 2>&1 || result=$?
grep -E '^XDRIVE (DSC|LMV|EGS|EME|DDE) [[:xdigit:]]{6}$' "$tmp/check.txt" || true
grep -E '^XDRIVE MOST (ready|no_attach|link_invalid|no_tunnel|open_failed) attached=[01] tunnel=[[:xdigit:]]{4}$' "$tmp/check.txt" || true
grep -E '^XDRIVE MOST_REQUESTED 4\.[34]$' "$tmp/check.txt" || true
grep -E '^XDRIVE ECU_CHECK (DSC|LMV|EGS|EME|DDE) (ok|invalid_response|timeout|link_lost|send_failed|wait_error|ecu_negative|tunnel_negative|unknown) nrc=[[:xdigit:]]{2}$' "$tmp/check.txt" || true
grep -E '^TRACE transport (attempt=4\.[34]|requested=4\.[34] rc=[0-9]+|fallback=4\.3 reason=no_attach|result=(watchdog_timeout|interrupted|invalid_override)( outcome_unknown=1)?)$' "$tmp/check.txt" || true
grep -E '^XDRIVE GEARBOX (Automatic|Manual|Manual candidate|Unknown)$' "$tmp/check.txt" || true
if test "$result" = 0 && grep -qx 'XDRIVE STATUS Verified' "$tmp/check.txt"; then
    echo 'XDRIVE STATUS Verified'
    grep -E '^XDRIVE (DSC_LMV_FUNCTION|QUALIFIER) [[:xdigit:]]{2}$' "$tmp/check.txt" || true
elif test "$result" = 0 && grep -qx 'XDRIVE STATUS Manual' "$tmp/check.txt"; then
    echo 'XDRIVE STATUS Manual'
    grep -E '^XDRIVE (DSC_LMV_FUNCTION|QUALIFIER) [[:xdigit:]]{2}$' "$tmp/check.txt" || true
elif test "$result" = 0 && grep -qx 'XDRIVE STATUS Manual candidate' "$tmp/check.txt"; then
    echo 'XDRIVE STATUS Manual candidate'
    echo 'Manual gearbox candidate. Switching requires a fresh in-car CDS confirmation and neutral.'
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
# Prepare the assigned manifest before exact file verification or staging.
write_own_id "$planned_id" || exit 5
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
if ! scan_etch || test "$selected_id" != "$planned_id"; then echo 'Plugin ID changed. Installation stopped.'; exit 4; fi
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
