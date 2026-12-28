from pathlib import Path
import sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import formats
import extra, audio23
with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as temp:
    base=Path(temp)
    for module in [formats,extra,audio23]:
        module.R=base;module.F=base/'inputs'
    formats.F.mkdir()
    formats.tests()
    extra.test()
    audio23.suite()
