"""The tests run on the player's own PC, so nothing here may reach a program that is really
open: a run_all in a test must never close the HoYoPlay the player has open."""

from gachashift import runner

REAL_CLOSE_IDLE_HOYOPLAY = runner.close_idle_hoyoplay
runner.close_idle_hoyoplay = lambda cfg, log: None   # and so no note about it
