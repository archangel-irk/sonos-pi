# sonos-pi

A volume knob with a screen for one Sonos speaker, on a Raspberry Pi Zero 2 W.

- Screen: Pimoroni Pirate Audio, 240x240 ST7789 on SPI. Knob: Pimoroni RGB Encoder Breakout on I2C.
- System: Raspberry Pi OS Lite, Debian 13. In `/boot/firmware/config.txt`:

  ```
  dtparam=i2c_arm=on
  dtparam=spi=on
  # The screen uses GPIO 9 (MISO) as its data/command line, so SPI must not claim it.
  dtoverlay=spi0-2cs,no_miso
  ```

- `./deploy.sh` sends the last commit to the Pi, installs `requirements.txt` and restarts `sonosd`.
- `hardware_test.py` checks the screen and the knob without a speaker.
