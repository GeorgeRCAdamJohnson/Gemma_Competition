#!/usr/bin/env bash
# Retry the Drive mount on an existing session. Enter presses come from the fifo /tmp/remount_$1.in
# (send with: echo > /tmp/remount_<session>.in). Log /tmp/remount_$1.log
S="$1"
rm -f "/tmp/remount_$S.in"; mkfifo "/tmp/remount_$S.in"
( exec 3>"/tmp/remount_$S.in"; sleep 3600 ) &
~/colabw drivemount -s "$S" < "/tmp/remount_$S.in" 2>&1 | tee "/tmp/remount_$S.log"
