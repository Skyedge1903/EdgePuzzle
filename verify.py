"""Read the original double-set format and independently verify every adjacency."""
from pathlib import Path
import csv
from collections import Counter

ROOT=Path(__file__).resolve().parent
TILES=ROOT/'data/eternity2/eternity2_256.csv'
ORIGINAL=ROOT/'archive/original/solutions_double_set_search'
BASELINE=next(ORIGINAL.glob('solution_setB_061*'))
CLUES={135:(139,0),210:(181,0),45:(255,0),34:(208,0),221:(249,1)}
UNIQUE={p for p,r in CLUES.values()}
SECOND={p:i for i,p in enumerate((p for p in range(1,257) if p not in UNIQUE),256)}
tiles=[tuple(map(int,row)) for row in csv.reader(TILES.read_text().splitlines())]
HEADER='i,j,instance_id,base_piece_1based,set_id,rotation'


def require(test,reason):
    if not test:
        raise ValueError(reason)


def check(board):
    require(len(board)==256,'size')
    count=Counter()
    sides=[]
    for i,code in enumerate(board):
        require(type(code)==int and 0<=code<1024,'piece')
        p,r=code//4+1,code%4
        require(i not in CLUES or CLUES[i]==(p,r),'clue')
        count[p]+=1
        require(count[p]<=(1 if p<=4 or p in UNIQUE else 2),'capacity')
        t=tiles[p-1]
        top,right,bottom,left=t[r:]+t[:r]
        y,x=divmod(i,16)
        require((top==-1,right==-1,bottom==-1,left==-1)==(y==0,x==15,y==15,x==0),'border')
        require(not y or sides[i-16][2]==top,'vertical')
        require(not x or sides[i-1][1]==left,'horizontal')
        sides.append((top,right,bottom,left))
    return 256-len(count)


def load(path):
    board=[None]*256
    used=set()
    lines=Path(path).read_text(encoding="utf-8-sig").splitlines()
    require(lines[0]==HEADER,'header')
    for row in csv.reader(lines[1:]):
        y,x,instance,p,b,r=map(int,row)
        require(0<=x<16 and 0<=y<16 and 0<=r<4 and b in (0,1),'coordinates')
        require(instance==(SECOND.get(p) if b else p-1) and instance not in used,'instance')
        require(board[y*16+x] is None,'position')
        used.add(instance)
        board[y*16+x]=(p-1)*4+r
    check(board)
    return board


def export(board):
    check(board)
    rows=[HEADER]
    seen=set()
    for i,v in enumerate(board):
        p,r=v//4+1,v%4
        b=int(p in seen)
        rows.append(f'{i//16},{i%16},{SECOND[p] if b else p-1},{p},{b},{r}')
        seen.add(p)
    return '\n'.join(rows)+'\n'


if __name__=='__main__':
    import sys
    for path in sys.argv[1:] or sorted(ORIGINAL.glob('*.csv')):
        print(Path(path).name, '480/480 B =',check(load(path)))
