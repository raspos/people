"""발행본과 렌더 결과의 요소 위치를 같은 방법으로 재서 비교(가운데 인물 영역 제외)."""
import sys
from PIL import Image
import numpy as np
R={"date":(20,20,330,70),"kicker":(330,45,760,100),"name":(300,100,800,215),"sub":(300,215,800,265),"logo":(880,15,1060,90),
"lbl_lt":(40,312,380,353),"val_lt":(40,360,380,455),"ln_lt1":(40,458,380,490),"ln_lt2":(40,490,380,520),
"lbl_rt":(820,312,1045,353),"val_rt":(780,360,1045,455),"ln_rt1":(780,458,1045,490),"ln_rt2":(780,490,1045,520),
"lbl_lm":(40,537,380,578),"val_lm":(40,585,380,680),"ln_lm1":(40,683,380,715),
"lbl_rm":(700,537,1045,578),"val_rb":(780,810,1045,905),"ln_rb1":(780,908,1045,940),
"src":(30,1015,600,1060),"url":(800,1015,1050,1060)}
def boxes(path):
    a=np.array(Image.open(path).convert("RGB")).astype(int); out={}
    for k,(x0,y0,x1,y1) in R.items():
        ys,xs=np.where(a[y0:y1,x0:x1,0]<140)
        out[k]=None if len(xs)==0 else (x0+xs.min(),y0+ys.min(),x0+xs.max(),y0+ys.max())
    return out
if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")
    ref,got=boxes(sys.argv[1]),boxes(sys.argv[2])
    worst=0
    for k in R:
        r,g=ref[k],got[k]
        d=None if (r is None or g is None) else [int(g[i]-r[i]) for i in range(4)]
        if d: worst=max(worst,max(abs(x) for x in d))
        print(f"{k:8s} ref={r} got={g} diff={d}")
    print("최대 차이 px:",worst)
