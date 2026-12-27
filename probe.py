import urllib.request,time,zipfile,io,re,collections,os
UA={"User-Agent":"Mozilla/5.0"}
B="https://mopsov.twse.com.tw/server-java/FileDownLoad?step=9&functionName=show_file2&fileName=tifrs-{y}Q{q}.zip&filePath=/ifrs/{y}/"
C=['1101','2330','2317','2882','2801','2855','2851','2412','2603','8454','4205','6598','1258']
os.makedirs('sample',exist_ok=True)
for y,q in ((2013,1),(2013,4),(2016,2),(2018,4),(2019,1),(2026,3)):
    d=urllib.request.urlopen(urllib.request.Request(B.format(y=y,q=q),headers=UA),timeout=600).read(); z=zipfile.ZipFile(io.BytesIO(d)); I=z.namelist()
    o=zipfile.ZipFile(f'sample/{y}Q{q}.zip','w',zipfile.ZIP_DEFLATED,compresslevel=9)
    for x in I:
        if any(f'-{c}-' in x for c in C): o.writestr(x,z.read(x))
    o.close()
    n=collections.Counter(re.search(r'-(\w+)-\d{4}Q',x).group(1) for x in I if re.search(r'-(\w+)-\d{4}Q',x)); print('GOT',y,q,len(I),'同公司多檔',sum(v>1 for v in n.values()),[x for x in I if [k for k,v in n.items() if v>1][:1] and f"-{[k for k,v in n.items() if v>1][0]}-" in x][:4],'怪檔名',[x for x in I if not re.search(r'-(\w+)-\d{4}Q',x)][:3]); time.sleep(5)
