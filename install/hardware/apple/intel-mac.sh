if omarchy-hw-x86; then
  if python "$OMARCHY_INSTALL/hardware/apple/omacarchy/hardware.py" supports; then
    python "$OMARCHY_INSTALL/hardware/apple/omacarchy/hardware.py" target
  else
    source "$OMARCHY_INSTALL/hardware/apple/fix-t2.sh"
  fi
fi
