"""Combat component and stock Magnet Spike together, including remote E530."""
from pathlib import Path
from unittest.mock import patch
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/"forntier-skills/tests")]
import stock_replay
import verify_hiden_magnet as star
from verify_style import Game

def replay(sdk,folder):
    load=Game.load
    api=star.api_for
    def controller(g,path,base,*args,**kwargs):
        if path.name=="magnet_spike.nro":
            path=folder / path.name
            g.stock_magnet=base
        return load(g,path,base,*args,**kwargs)
    def service(g,name,tag):
        if tag==b"MGS1":
            stock_replay.activate(g,{16:g.stock_magnet})
        return api(g,name,tag)
    with patch.object(Game,"load",controller), patch.object(star,"api_for",service):
        star.verify(sdk)

if __name__=="__main__":
    replay(*map(Path,sys.argv[1:]))
