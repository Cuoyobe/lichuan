"""Local rotating operational counters. Never persist exception messages, paths or media data."""
import logging, logging.handlers, os, sys, threading, time
from pathlib import Path
log=logging.getLogger('lichuan.local')
log.propagate=False
log.addHandler(logging.NullHandler())
VERSION='2.5.0'

def failure(where,exc):
    frame=exc.__traceback__
    while frame and frame.tb_next:frame=frame.tb_next
    site=('%s:%d'%(Path(frame.tb_frame.f_code.co_filename).name,frame.tb_lineno)) if frame else '-'
    log.warning('event=%s type=%s site=%s errno=%s',where,type(exc).__name__,site,getattr(exc,'errno',None))

def timing(op,start):
    ms=round((time.monotonic()-start)*1000)
    if ms>=750 or op in {'init','rename','verify','restore','export'}:
        log.info('event=%s elapsed_ms=%d',op,ms)

def start(root):
    try:
        folder=Path(root)/'logs'
        folder.mkdir(parents=True,exist_ok=True)
        dest=logging.handlers.RotatingFileHandler(folder/'app.log',maxBytes=524288,backupCount=3,encoding='utf-8',delay=True)
        dest.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        log.addHandler(dest);log.setLevel(logging.INFO)
        logging.raiseExceptions=False
        log.info('start version=%s',VERSION)
        sys.excepthook=lambda cls,exc,tb:failure('unhandled',exc)
        threading.excepthook=lambda args:failure('thread',args.exc_value)
    except OSError:pass
