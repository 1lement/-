"""Generate local web previews with the production motion engine."""
import importlib
from pathlib import Path
import sys
import types

ROOT=Path(__file__).resolve().parents[1]
pkg=types.ModuleType('bunker_preview')
pkg.__path__=[str(ROOT)]
sys.modules[pkg.__name__]=pkg
art=importlib.import_module('bunker_preview.cogs.art')
for status,title,lines in (
    ('open','ВСТУПИТЬ В КЛАН',['НАБОР ОТКРЫТ','[TAG] • НАЗВАНИЕ КЛАНА','16+ / 1000 часов','Микрофон • Заявка через Discord']),
    ('closed','НАБОР ЗАКРЫТ',['НАБОР ЗАКРЫТ','[TAG] • НАЗВАНИЕ КЛАНА','Следите за объявлениями штаба.']),
):
    (ROOT/'bunker_ui'/f'recruit-{status}.gif').write_bytes(art.render(0,title,lines))