import urllib.request,time,zipfile,io,re,sys,collections
UA={"User-Agent":"Mozilla/5.0"}
B="https://mopsov.twse.com.tw/server-java/FileDownLoad?step=9&fileName=tifrs-{y}Q{q}.zip&filePath=/ifrs/{y}/"
for y,q in ((2026,3),(2018,3),(2013,1)):
    t=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request(B.format(y=y,q=q),headers=UA),timeout=300)
        print(y,q,r.status,dict(r.headers)); d=r.read(); print('大小MB',len(d)/1e6,'秒',round(time.time()-t),d[:60])
        z=zipfile.ZipFile(io.BytesIO(d)); n=z.namelist(); print('檔數',len(n),n[:4],n[-2:]); 
        print('副檔名',collections.Counter(x.rsplit('.',1)[-1] for x in n),'解壓MB',sum(i.file_size for i in z.infolist())/1e6)
        c=[x for x in n if '-1101-' in x or '_1101_' in x]; print('1101',c)
        for x in c[:1]:
            s=z.read(x).decode('utf-8','replace'); print(len(s))
            for w in ('Inventories','AccountsReceivable','OperatingRevenue"','ifrs-full:Revenue','GrossProfit','CashFlowsFromUsedInOperatingActivities','PurchaseOfPropertyPlantAndEquipment'):
                for m in list(re.finditer(w,s))[:2]: print('  ',w,repr(s[max(0,m.start()-90):m.start()+230]))
    except Exception as e: print(y,q,'失敗',type(e).__name__,e,round(time.time()-t))
    time.sleep(5)
