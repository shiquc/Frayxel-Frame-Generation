import csv,sys
from collections import defaultdict
d=defaultdict(list)
for r in csv.DictReader(open(sys.argv[1])):
 if r['diff32'] is not None:d[r['version'],r['n']].append(r)
for k,v in sorted(d.items()):
 rel=[100*(int(r['SSE'])-int(r['refSSE']))/max(1,int(r['refSSE'])) for r in v]
 t=lambda m:sum(int(r[m]) for r in v)
 print(k,len(v),'%SSE L1',*[round(100*(t(m)/t('ref'+m)-1),5) for m in ('SSE','L1')],'win/loss',sum(x<0 for x in rel),sum(x>0 for x in rel),'min/max',round(min(rel),4),round(max(rel),4), 'diff32',t('diff32'))
