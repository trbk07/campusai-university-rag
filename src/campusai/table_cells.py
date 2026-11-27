"""Literal grid ownership proved by a complete native PDF rectangle tiling.

The grid is never filled or rewritten. Blank slots may point to an original
merged cell only when its physical rectangle covers that exact row and column.
"""
import hashlib
import json
import math

KIND='native-cell-rectangles-v1'

def grid_hash(grid):
    return hashlib.sha256(json.dumps(grid,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()

def owners(grid,proof):
    if not isinstance(grid,dict) or not isinstance(proof,dict) or proof.get('kind')!=KIND:return None
    headers=grid.get('headers');rows=grid.get('rows')
    if (not isinstance(headers,list) or not 2<=len(headers)<=32 or not isinstance(rows,list)
        or not 1<=len(rows)<=512 or any(not isinstance(r,list) or len(r)!=len(headers) for r in rows)
        or any(not isinstance(s,str) for r in [headers,*rows] for s in r)):return None
    if proof.get('grid_sha256')!=grid_hash(grid):return None
    xs=proof.get('x_edges');ys=proof.get('y_edges');rectangles=proof.get('rectangles')
    height=len(rows)+1;width=len(headers);raw=[headers,*rows]
    if not isinstance(xs,list) or len(xs)!=width+1 or not isinstance(ys,list) or len(ys)!=height+1:return None
    if any(type(n) not in (int,float) or not math.isfinite(n) for n in xs+ys):return None
    if xs!=sorted(set(xs)) or ys!=sorted(set(ys)):return None
    if not isinstance(rectangles,list) or not 1<=len(rectangles)<=16384:return None
    coverage=[[None]*width for _ in range(height)]
    for cell in rectangles:
        if not isinstance(cell,(list,tuple)) or len(cell)!=6:return None
        row,column,x0,y0,x1,y1=cell
        if type(row) is not int or type(column) is not int or not 0<=row<height or not 0<=column<width:return None
        if any(type(n) not in (int,float) or not math.isfinite(n) for n in (x0,y0,x1,y1)):return None
        if x0!=xs[column] or y0!=ys[row] or x1 not in xs or y1 not in ys:return None
        right=xs.index(x1);bottom=ys.index(y1)
        if right<=column or bottom<=row:return None
        for r in range(row,bottom):
            for c in range(column,right):
                if coverage[r][c] is not None:return None
                if (r,c)!=(row,column) and raw[r][c].strip():return None
                coverage[r][c]=(row,column)
    return coverage if all(owner is not None for row in coverage for owner in row) else None

def from_rectangles(raw,rectangles):
    if not raw or len(raw)<2:return None
    cells=[]
    if len(rectangles)!=len(raw):return None
    for r,row in enumerate(rectangles):
        if len(row)!=len(raw[0]):return None
        for c,box in enumerate(row):
            if box is not None:
                if not isinstance(box,(list,tuple)) or len(box)!=4:return None
                if any(type(n) not in (int,float) or not math.isfinite(n) for n in box):return None
                cells.append([r,c,*box])
    proof=dict(kind=KIND,grid_sha256=grid_hash(dict(headers=raw[0],rows=raw[1:])),
               x_edges=sorted({box[i] for row in rectangles for box in row if box is not None for i in (0,2)}),
               y_edges=sorted({box[i] for row in rectangles for box in row if box is not None for i in (1,3)}),
               rectangles=cells)
    return proof if owners(dict(headers=raw[0],rows=raw[1:]),proof) is not None else None
