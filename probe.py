import urllib.request,time,zipfile,io,re,collections
UA={"User-Agent":"Mozilla/5.0"}
P="https://mopsov.twse.com.tw/mops/web/ajax_t203sb02"
t=urllib.request.urlopen(urllib.request.Request(P,headers=UA),timeout=60).read().decode('utf-8','replace')
print('LIST',sorted(set(re.findall(r'tifrs-(\d{4}Q\d)\.zip',t))))
B="https://mopsov.twse.com.tw/server-java/FileDownLoad?step=9&functionName=show_file2&fileName=tifrs-{y}Q{q}.zip&filePath=/ifrs/{y}/"
for y,q in ((2026,3),(2018,4),(2013,1)):
    t0=time.time()
    try:
        r=urllib.request.urlopen(urllib.request.Request(B.format(y=y,q=q),headers=UA),timeout=600); d=r.read()
        print('GOT',y,q,'MB',round(len(d)/1e6,1),'sec',round(time.time()-t0),r.headers.get('Last-Modified'))
        z=zipfile.ZipFile(io.BytesIO(d)); I=z.infolist(); print('GOT files',len(I),'unzipMB',round(sum(i.file_size for i in I)/1e6),[i.filename for i in I[:3]],'最新檔時間',max(i.date_time for i in I),collections.Counter(re.sub(r'-\d{4,6}-','-CODE-',i.filename.split('/')[-1]).rsplit('-',1)[0] if 1 else 0 for i in I).most_common(12))
        for x in [i.filename for i in I if '-1101-' in i.filename][:2]:
            s=z.read(x).decode('utf-8','replace'); print('GOT 1101',x,len(s))
            if s.count('ix:nonFraction'):
                f=re.findall(r'<ix:nonFraction([^>]*)>(.*?)</ix:nonFraction>',s,re.S)
                g=[(re.search(r'name="([^"]+)"',a).group(1),re.search(r'contextRef="([^"]+)"',a).group(1),re.search(r'scale="([^"]+)"',a).group(1) if 'scale' in a else '',re.search(r'sign="([^"]+)"',a).group(1) if 'sign=' in a else '',re.sub('<[^>]+>','',b).strip()) for a,b in f]
            else:
                g=[(a,re.search(r'contextRef="([^"]+)"',b).group(1),re.search(r'decimals="([^"]+)"',b).group(1) if 'decimals' in b else '','',c) for a,b,c in re.findall(r'<([\w\-]+:[\w]+)([^>]*contextRef="[^>]*)>([^<]*)<',s)]
            ctx=collections.Counter(h[1] for h in g); print('GOT facts',len(g),ctx.most_common(12))
            pat=re.compile(r'Inventor|AccountsReceivable|NotesReceivable|:Revenue$|OperatingRevenue$|OperatingCosts|GrossProfit|ProfitLossFromOperating|NonoperatingIncome|ProfitLossBeforeTax|IncomeTaxExpenseCont|:ProfitLoss$|ProfitLossAttributableToOwners|BasicEarningsLossPerShare$|NetCashFlowsFromUsedInOperating|PurchaseOfPropertyPlant|PropertyPlantAndEquipment.*Purchase|:Assets$|:Liabilities$|:Equity$|ShareCapital$|OrdinaryShare$|ContractLiab')
            seen=set()
            for h in g:
                if pat.search(h[0]) and not re.search('Member|_ifrs|Axis|_tifrs',h[1]) and (h[0],h[1]) not in seen: seen.add((h[0],h[1])); print('FACT',*h)
    except Exception as e: print('GOT 失敗',y,q,type(e).__name__,e)
    time.sleep(5)
