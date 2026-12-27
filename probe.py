import urllib.request,time,re,html
UA={"User-Agent":"Mozilla/5.0"}
def g(u,d=None):
    try:
        r=urllib.request.urlopen(urllib.request.Request(u,data=d,headers=UA),timeout=60); b=r.read(400000); return r.status,b
    except Exception as e: return type(e).__name__,str(e).encode()
s,b=g("https://mopsov.twse.com.tw/server-java/FileDownLoad?step=9&fileName=tifrs-2026Q3.zip&filePath=/ifrs/2026/"); print('ERR',s,b.decode('utf-8','replace'),'|',b.decode('cp950','replace'))
time.sleep(3)
for u in ("https://mopsov.twse.com.tw/mops/web/t203sb02","https://mopsov.twse.com.tw/mops/web/ajax_t203sb02"):
    s,b=g(u); t=b.decode('utf-8','replace'); print('PAGE',u,s,len(t))
    for m in re.findall(r"<form.*?</form>|<a [^>]*(?:zip|FileDownLoad)[^>]*>.*?</a>|<input[^>]*(?:zip|hidden)[^>]*>|onclick=[^>]*zip[^>]*",t,re.S|re.I)[:14]: print('  ',re.sub(r'\s+',' ',m)[:500])
    i=t.find('.zip'); print('  zip at',i,re.sub(r'\s+',' ',t[max(0,i-700):i+300]) if i>0 else re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',t))[:600])
    time.sleep(3)
