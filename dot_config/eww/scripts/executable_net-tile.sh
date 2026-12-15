#!/bin/sh
# Click on a tile of the network panel: unfolds tile $1, folding the open
# one ($2, empty if none), or folds $1 when it is the open one.
#
# The animation must not stall: a tile's content (net_has_ID) is built
# before it unfolds and dropped only once it has folded (net_folding while
# it folds), so the slide only moves what is there; Wi-Fi rows past the
# first ones are built once the tile has unfolded (net_settled). See
# net-detail in panels.yuck.

FOLD=0.3  # the slide (200ms, .fold in eww.scss) and some

if [ "$1" = settle ]; then
    # $2 the tile the click unfolded ("" if it folded one), $3 the one open before
    sleep "$FOLD"
    now=$(eww get net_open)
    if [ -n "$3" ] && [ "$now" != "$3" ]; then
        if [ "$(eww get net_folding)" = "$3" ]; then
            eww update "net_has_$3=false" net_folding=
        else
            eww update "net_has_$3=false"
        fi
    fi
    [ "$now" = "$2" ] && eww update "net_settled=$2"
    exit 0
fi

id=$1 open=$2
if [ "$open" = "$id" ]; then
    eww update net_open= "net_folding=$id"
    id=
else
    eww update "net_has_$id=true"
    # GTK must draw it folded first, or the slide would have no start
    sleep 0.02
    eww update "net_open=$id" "net_folding=$open"
fi
# eww stops click commands after a while: the rest runs on its own
setsid -f "$0" settle "$id" "$open" >/dev/null 2>&1
