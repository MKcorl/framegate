"""Frozen serial schedule and exact C timing segment contract."""
from itertools import permutations
import math
import random

SEED = 729041
FILES = ['PROTOCOL.md','allocate.py','effect.py','storage.py','storage.c.in']
CLIPS = [f'v{x:02}' for x in range(1,18)]
TRIPLET = ('nativeA','heap','static')
PAIR = ('jsA','node')


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def schedule():
    rng = random.Random(SEED)
    perms = list(permutations(TRIPLET))
    triplets = {k:rng.sample(perms,6) for k in CLIPS}
    pairs = {k:rng.sample([PAIR]*3+[PAIR[::-1]]*3,6) for k in CLIPS}
    for b in range(6):
        groups = [(k,design[k][b]) for k in CLIPS for design in (triplets,pairs)]
        rng.shuffle(groups)
        for k,group in groups:
            for t in group:
                yield b,k,t


def check_parts(row):
    split,us = row['split'],row['us']
    need(len(us)==18 and all(type(v) in (float,int) and math.isfinite(v) and v>0
                            for v in us), 'trial count or unit')
    need(0 < sum(us) < 1000*row['wall_ms'] and row['peak_bytes']>0, 'timer scale')
    if row['target'] not in ('static','heap'):
        need(split is None,'unexpected C ticks')
        return
    hz = split['hz']
    need(type(hz) is int and hz>0 and split['bytes']==172848,'bad frequency or result size')
    for a,b,total in zip(split['construct'],split['release'],us,strict=True):
        need(type(a) is type(b) is int and a>0 and b>=0,'invalid ticks')
        need(total==(a+b)*(1e6/hz),'split timing mismatch')
