import json
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
L=json.load(open('log10.json'))
pend=[
 ("LinkedIn","HeyBrain (ChainGPT)","Head of Sales HeyBrain - Asia","India","Remote","1 week ago","https://www.linkedin.com/jobs/view/4495168710/","4495168710"),
 ("LinkedIn","Instawork","Head of Partnerships - Instawork Robotics Labs","Bengaluru","On-site","2 weeks ago","https://www.linkedin.com/jobs/view/4492574045/","4492574045"),
 ("LinkedIn","B4Valid","Head of Lead Generation","Bengaluru","Remote","9 Dec 2026","https://www.linkedin.com/jobs/view/4499321287/","4499321287"),
 ("LinkedIn","Power Bridge","Business Development Manager - Advanced Computing","Bengaluru","On-site","3 weeks ago","https://www.linkedin.com/jobs/view/4491118308/","4491118308"),
 ("LinkedIn","Keonos","Head of Sales - Salesforce Consulting","India","Remote","2 weeks ago","https://www.linkedin.com/jobs/view/4492145998/","4492145998"),
 ("Naukri","Happiest Minds Technologies","Associate Director - Alliances","Bengaluru","On-site","12 days ago","https://www.naukri.com/job-listings-associate-director-alliances-alliance-management-happiest-minds-technologies-bengaluru-13-to-18-years-271126030576","271126030576"),
 ("iimjobs","Apexon","Client Partner - IT Staffing","Chennai or Bangalore","Not stated","2 weeks ago","https://www.iimjobs.com/j/1746774","1746774"),
 ("iimjobs","Infoneo Technologies","Enterprise Sales Lead - IT Services","Multiple","Not stated","1 week ago","https://www.iimjobs.com/j/1748582","1748582"),
]
ids={r[7] for r in L}
for p in pend:
  if p[7] not in ids:
    L.append(list(p)+["Approved, not yet submitted","","Resume-Suman Nanda.pdf (planned)","You approved this in Batch 2. Chrome disconnected before I could submit it","I submit it when Chrome reconnects"])
json.dump(L,open('log10.json','w'),indent=0)
H=["Portal","Company","Role","Location","Work model","Posted","Link","Job ID","Status","Date and time","Documents","Evidence or reason","Next step"]
wb=Workbook(); ws=wb.active; ws.title="Summary"
a=wb.create_sheet("Applications")
hf=Font(name="Arial",bold=True,color="FFFFFF"); fill=PatternFill("solid",fgColor="1F3864"); f=Font(name="Arial",size=10)
thin=Side(style="thin",color="BFBFBF")
for c,h in enumerate(H,1):
  x=a.cell(row=1,column=c,value=h); x.font=hf; x.fill=fill; x.alignment=Alignment(wrap_text=True,vertical="top")
order={"Submitted and verified":0,"Approved, not yet submitted":1,"Needs your input":2,"Already applied":3,"Skipped":4}
L.sort(key=lambda r:(order.get(r[8],9),r[1]))
for i,r in enumerate(L,2):
  for c,v in enumerate(r,1):
    x=a.cell(row=i,column=c,value=v); x.font=f; x.alignment=Alignment(wrap_text=True,vertical="top"); x.border=Border(bottom=thin)
  if r[6].startswith("http"): a.cell(row=i,column=7).hyperlink=r[6]; a.cell(row=i,column=7).font=Font(name="Arial",size=10,color="2E75B6",underline="single")
W=[13,30,40,16,11,16,34,16,22,18,26,60,40]
for c,w in enumerate(W,1): a.column_dimensions[get_column_letter(c)].width=w
a.freeze_panes="A2"; a.auto_filter.ref=f"A1:M{len(L)+1}"
n=len(L)+1
ws["A1"]="Suman Saurabh Nanda - Job applications, 9 Dec 2026 run"; ws["A1"].font=Font(name="Arial",bold=True,size=14,color="1F3864")
ws["A2"]="Window: posted in the last 30 days. Bengaluru or remote India. Resume-Suman Nanda.pdf used for every application"; ws["A2"].font=Font(name="Arial",size=10,italic=True)
ws["A4"]="Status"; ws["B4"]="Count"
for c in ("A4","B4"): ws[c].font=hf; ws[c].fill=fill
st=["Submitted and verified","Approved, not yet submitted","Needs your input","Already applied","Skipped"]
for i,s in enumerate(st,5):
  ws.cell(row=i,column=1,value=s).font=f
  ws.cell(row=i,column=2,value=f'=COUNTIF(Applications!$I$2:$I${n},A{i})').font=f
ws.cell(row=10,column=1,value="Total roles reviewed in this run").font=Font(name="Arial",bold=True)
ws.cell(row=10,column=2,value=f"=SUM(B5:B9)").font=Font(name="Arial",bold=True)
ws.cell(row=11,column=1,value="Check: rows in Applications").font=f
ws.cell(row=11,column=2,value=f"=COUNTA(Applications!$H$2:$H${n})").font=f
ws.cell(row=13,column=1,value="Answers used on forms: total experience 15 years, location Bengaluru, notice period immediately available, current CTC 75 lakhs (7500000), expected CTC open for discussion or 7500000 where a number was required").font=f
ws.column_dimensions["A"].width=48; ws.column_dimensions["B"].width=12
wb.save("out/Suman_Job_Applications_9_Dec_2026_final.xlsx"); print(n-1)
