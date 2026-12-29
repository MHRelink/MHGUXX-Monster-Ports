"""Rebuild model, clips, combat script, audio and fire without historical packages."""
import sys
import build
import audio_bank
import flames
from sources import check

if __name__=="__main__":
    run=check(sys.argv[1])
    base=run/"base"
    base.mkdir()
    build.build(base,"delivery",trace=False)
    audio_bank.make(base,"delivery")
    flames.bake(base,"delivery")
