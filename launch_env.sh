#!/usr/bin/env bash

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1

if [ -z "$AGNOS_VERSION" ]; then
  # Stay on the installed C3 release. Never request a 3X OS on the original three.
  if [ -f /AGNOS ] && [ "$(cat /VERSION)" = 12.6 ]; then
    export AGNOS_VERSION="12.6"
  else
    export AGNOS_VERSION="12.8"
  fi
fi

export STAGING_ROOT="/data/safe_staging"
