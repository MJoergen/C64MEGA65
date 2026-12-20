#!/usr/bin/env bash

# MiSTer2MEGA65 (M2M) tools
#
# Create an empty config file: <size> bytes 0xFF. The FAT32 code of QNICE can
# neither create a file nor make it longer, so the config file has to be on the
# SD card with the right size. The Shell treats a file that starts with 0xFF as
# new: it uses the factory defaults and saves at the first change.
# "auto" reads OPTM_SIZE, OPTM_FLAGS, RMB_FILES and RMB_PATH_SIZE from
# CORE/vhdl/config.vhd (the menu bytes, the invisible settings and the records
# of the remembered files); it needs to be called from within M2M/tools.
# Details: doc/developers/menu.md, section "The config file"
#
# done by sy2002 in 2022 - 2026 and licensed under GPL v3

if [ $# -ne 2 ]; then
  echo "MiSTer2MEGA65 - Create empty config file. Usage: make_config.sh <filename> <size|auto>"
  echo "The size is OPTM_SIZE + OPTM_FLAGS + RMB_FILES * RMB_PATH_SIZE (see config.vhd): one byte per menu item,"
  echo "one per invisible setting and the records of the remembered files."
  exit
fi

# value of a "constant <name> : natural := <value>;" in config.vhd
config_constant() {
  grep -E "^constant $1[[:space:]]*:" "../../CORE/vhdl/config.vhd" | sed -E 's/.*:= *([0-9]+).*/\1/'
}

if [ "$2" = "auto" ]; then
  OPTM_SIZE=$(config_constant OPTM_SIZE)
  OPTM_FLAGS=$(config_constant OPTM_FLAGS)
  RMB_FILES=$(config_constant RMB_FILES)
  RMB_PATH_SIZE=$(config_constant RMB_PATH_SIZE)
  if [[ ! "$OPTM_SIZE" =~ ^[0-9]+$ ]] || [[ ! "$OPTM_FLAGS" =~ ^[0-9]+$ ]] ||
     [[ ! "$RMB_FILES" =~ ^[0-9]+$ ]] || [[ ! "$RMB_PATH_SIZE" =~ ^[0-9]+$ ]]; then
    echo "Error: Could not find OPTM_SIZE, OPTM_FLAGS, RMB_FILES and RMB_PATH_SIZE in ../../CORE/vhdl/config.vhd"
    exit 1
  fi
  SIZE=$((OPTM_SIZE + OPTM_FLAGS + RMB_FILES * RMB_PATH_SIZE))
elif [[ "$2" =~ ^[0-9]+$ ]] && [[ $2 -ge 1 ]]; then
  SIZE=$2
else
  echo "MiSTer2MEGA65 - Create empty config file. Usage: make_config.sh <filename> <size|auto>"
  echo "Error: <size> needs to be an integer which is >= 1 or 'auto'"
  exit 1
fi

configfile=""

for (( i=1; i<= $SIZE; i++ ))
do
    configfile="${configfile}\xff"
done

echo -ne "$configfile" > "$1"
