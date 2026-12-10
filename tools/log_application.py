import json,os,sys,datetime
p='/home/claude/work/apply/s10/log10.json'; L=json.load(open(p)) if os.path.exists(p) else []
row=sys.argv[1].split('|')
assert len(row)==12, len(row)
row.insert(9, datetime.datetime.utcnow().replace(tzinfo=datetime.timezone.utc).astimezone(datetime.timezone(datetime.timedelta(hours=5,minutes=30))).strftime('%Y-%m-%d %H:%M IST'))
L=[r for r in L if r[7]!=row[7]]+[row]
json.dump(L,open(p,'w'),indent=0); print(len(L), row[1], row[8])
