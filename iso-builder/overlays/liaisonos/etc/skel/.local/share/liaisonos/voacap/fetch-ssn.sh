#!/bin/bash
# Author  : Gaston Gonzalez
# Date    : 16 August 2025
# Purpose : Fetch SSNs for VOACAP prediction

cd "$(dirname "$(readlink -f "$0")")" || { echo "FAIL: cannot enter the folder of this script."; exit 1; }

FILE="ssn.txt"
URL="https://www.sidc.be/silso/FORECASTS/prediML.txt"
NEW="${FILE}.new"
LINE='^[0-9]{4} [0-9]{2} +[0-9.]+ *: +[0-9.]+'

if command -v curl >/dev/null 2>&1; then
  curl -s -f -L -m 40 -o "${NEW}" "${URL}"
else
  wget -q -T 40 -O "${NEW}" "${URL}"
fi
if [[ $? -ne 0 ]]; then
  rm -f "${NEW}"
  echo "FAIL: the sunspot table could not be downloaded (no Internet?): ${URL}"
  echo "The table in use is unchanged. Last month it holds: $(tail -1 "${FILE}" 2>/dev/null | cut -c1-7)"
  exit 1
fi

# What came down must be the table, not an error page.
if [[ $(grep -cE "${LINE}" "${NEW}") -lt 6 ]]; then
  rm -f "${NEW}"
  echo "FAIL: what was downloaded is not a sunspot table. The table in use is unchanged."
  exit 1
fi

# New months replace the same months; older months already here are kept.
{ grep -E "${LINE}" "${NEW}"
  [[ -f "${FILE}" ]] && grep -E "${LINE}" "${FILE}" | grep -v -F -f <(grep -E "${LINE}" "${NEW}" | cut -c1-7)
} | sort > "${FILE}.merged"
if [[ ! -s "${FILE}.merged" ]]; then
  rm -f "${NEW}" "${FILE}.merged"
  echo "FAIL: the new table could not be written (disk full?). The table in use is unchanged."
  exit 1
fi
mv -f "${FILE}.merged" "${FILE}" && rm -f "${NEW}"
echo "OK: sunspot table updated. It now covers $(head -1 "${FILE}" | cut -c1-7) to $(tail -1 "${FILE}" | cut -c1-7)."
