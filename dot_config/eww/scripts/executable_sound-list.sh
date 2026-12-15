#!/bin/sh
# Click on a device row of the sound panel: unfolds or folds the device list
# $1 (out, in); $2 is whether it is unfolded now (true, false).
#
# While a list folds, sound_$1_folding is set (to a token of this click), so
# only folding animates: when the devices change while it is folded, its
# height changes at once (see sound-fold in panels.yuck).

FOLD=0.3  # the slide (200ms, .fold in eww.scss) and some

if [ "$1" = settle ]; then
    # $2 the list, $3 the token of the click that folded it
    sleep "$FOLD"
    # a later click folding it again has its own token
    [ "$(eww get "sound_$2_folding")" = "$3" ] && eww update "sound_$2_folding="
    exit 0
fi

if [ "$2" = true ]; then
    token=$$
    eww update "sound_$1_list=false" "sound_$1_folding=$token"
    # eww stops click commands after a while: the rest runs on its own
    setsid -f "$0" settle "$1" "$token" >/dev/null 2>&1
else
    eww update "sound_$1_list=true"
fi
