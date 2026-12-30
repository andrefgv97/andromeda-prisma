#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export PRISMA_PROFILE=1
export PRISMA_HOME="${PRISMA_HOME:-$HOME/.andromeda-prisma}"
profile="$PRISMA_HOME/perfil/5.3"
umask 077
mkdir -p "$profile/config" "$profile/scripts" "$profile/datafiles" "$profile/extensions"
export BLENDER_USER_CONFIG="$profile/config"
export BLENDER_USER_SCRIPTS="$profile/scripts"
export BLENDER_USER_DATAFILES="$profile/datafiles"
export BLENDER_USER_EXTENSIONS="$profile/extensions"
if [ -x "$here/blender" ]; then
    program="$here/blender"
else
    export BLENDER_SYSTEM_SCRIPTS="$here/scripts"
    if [ "$(uname -s)" = Darwin ]; then
        program="${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}"
    else
        program="${BLENDER:-blender}"
    fi
fi
exec "$program" --disable-autoexec --app-template Andromeda_Prisma "$@"
