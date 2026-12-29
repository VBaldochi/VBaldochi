from collections import Counter
from pathlib import Path
from html import escape
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from math import sin, cos, pi
import os,json,urllib.request,time

def api(q,**args):
    body=json.dumps(dict(query=q,variables=args)).encode()
    req=urllib.request.Request("https://api.github.com/graphql",body,{"Authorization":"Bearer "+os.environ["PROFILE_TOKEN"],"Content-Type":"application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req,timeout=60) as res:
                data=json.load(res)
            if data.get("errors"): raise ValueError("Incomplete GitHub response")
            return data["data"]["viewer"]
        except (OSError,ValueError):
            if attempt==2: raise RuntimeError("Collection failed, preserving published charts") from None
            time.sleep(3*(attempt+1))

def collect():
    cal=api("{viewer{id login contributionsCollection{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}")
    assert cal['login']=='VBaldochi'
    days={date.fromisoformat(d['date']):d['contributionCount'] for w in cal['contributionsCollection']['contributionCalendar']['weeks'] for d in w['contributionDays']}
    start=min(days).isoformat()
    args=dict(uid=cal['id'],since=start+'T00:00:00Z')
    history='history(first:50,author:{id:$uid},since:$since AFTER){nodes{committedDate additions deletions} pageInfo{hasNextPage endCursor}}'
    requests='pullRequests(first:50,orderBy:{field:CREATED_AT,direction:DESC} AFTER){nodes{createdAt author{login}} pageInfo{hasNextPage endCursor}}'
    fields="""name isPrivate isFork primaryLanguage{name}
        languages(first:100,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}} totalSize}
        defaultBranchRef{target{... on Commit{all:history(first:1,author:{id:$uid}){totalCount} HIST }}}
        PRS""".replace('HIST',history).replace('PRS',requests).replace(' AFTER','')
    query="""query($uid:ID!,$since:GitTimestamp!,$cursor:String){viewer{
        repositories(first:6,after:$cursor,ownerAffiliations:[OWNER]){nodes{FIELDS} pageInfo{hasNextPage endCursor}}
    }}""".replace('FIELDS',fields)
    stats=Counter()
    main,volume,hours,weekdays=Counter(),Counter(),Counter(),Counter()
    zone=ZoneInfo('America/Sao_Paulo')
    cursor=None
    while True:
        page=api(query,cursor=cursor,**args)['repositories']
        for item in page['nodes']:
            name=item['name']
            if name.lower()!='vbaldochi':
                stats['private' if item['isPrivate'] else 'public']+=1
                if item['primaryLanguage']: main[item['primaryLanguage']['name']]+=1
                if not item['isFork']:
                    for edge in item['languages']['edges']: volume[edge['node']['name']]+=edge['size']
                    stats['bytes']+=item['languages']['totalSize']
            if item['isFork']: continue
            pr=item['pullRequests']
            while True:
                stats['prs']+=sum(1 for p in pr['nodes'] if p['createdAt'][:10]>=start and (p['author'] or {}).get('login')=='VBaldochi')
                if not pr['pageInfo']['hasNextPage'] or pr['nodes'][-1]['createdAt'][:10]<start: break
                pr=api('query($name:String!,$cursor:String!){viewer{repository(name:$name){'+requests.replace('AFTER',',after:$cursor')+'}}}',name=name,cursor=pr['pageInfo']['endCursor'])['repository']['pullRequests']
            if not item['defaultBranchRef']: continue
            target=item['defaultBranchRef']['target']
            stats['all']+=target['all']['totalCount']
            hist=target['history']
            while True:
                for c in hist['nodes']:
                    dt=datetime.fromisoformat(c['committedDate']).astimezone(zone)
                    hours[dt.hour]+=1
                    weekdays[dt.weekday()]+=1
                    stats['commits']+=1
                    stats['added']+=c['additions']
                    stats['removed']+=c['deletions']
                if not hist['pageInfo']['hasNextPage']: break
                hist=api('query($uid:ID!,$since:GitTimestamp!,$name:String!,$cursor:String!){viewer{repository(name:$name){defaultBranchRef{target{... on Commit{'+history.replace('AFTER',',after:$cursor')+'}}}}}}',name=name,cursor=hist['pageInfo']['endCursor'],**args)['repository']['defaultBranchRef']['target']['history']
        if not page['pageInfo']['hasNextPage']: break
        cursor=page['pageInfo']['endCursor']
    if not stats['private'] or not stats['bytes'] or stats['all']<stats['commits']: raise RuntimeError('Incomplete aggregate data')
    if min(days)<=date(2026,1,1) and max(days)>=date(2026,12,29) and (stats['commits']<210 or stats['prs']<5): raise RuntimeError('Incomplete history')
    return stats,main,volume,hours,weekdays,days

theme="""<style>
svg{--bg:#091626;--panel:#10233a;--line:#243b53;--ink:#f1f7ff;--muted:#afc5dc;--mint:#4ce9cd;--blue:#69aaff}
@media(prefers-color-scheme:light){svg{--bg:#edf5fd;--panel:#ffffff;--line:#ccdeef;--ink:#09213e;--muted:#415e7e;--mint:#007767;--blue:#165cd0}}
text{font-family:Arial,sans-serif;font-variant-numeric:tabular-nums}
.mono{font-family:Consolas,monospace;letter-spacing:1px}
@media(prefers-reduced-motion:reduce){*{animation:none!important}.moving{display:none!important}}
</style>"""
def color(c): return c if c.startswith('#') else 'var(--'+c+')'
def box(x,y,w,h,c='panel',r=6):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color(c)}"/>'
def label(x,y,value,size=17,c='muted',bold=400,anchor='start',mono=False):
    cls='mono' if mono else ''
    return f'<text x="{x}" y="{y}" class="{cls}" fill="{color(c)}" font-weight="{bold}" font-size="{size}" text-anchor="{anchor}">{escape(str(value))}</text>'
def svg(file,h,body):
    Path(file+'.svg').write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{h}" viewBox="0 0 960 {h}">'+theme+box(0,0,960,h,'bg',20)+body+'</svg>',encoding='utf8')

def draw(stats,main,volume,hours,weekdays,days):
    last=max(days)
    streak=best=0
    for d in sorted(days):
        streak=streak+1 if days[d] else 0
        best=max(streak,best)
    s=label(30,40,'01  /  GITHUB ACTIVITY',17,'mint',700,mono=True)+label(930,40,last.strftime('%d %b %Y'),17,anchor='end')
    for i,(name,n) in enumerate([('Commits',stats['commits']),('Pull requests',stats['prs']),('Contributions',sum(days.values())),('Streak · days',streak),('Best · days',best)]):
        x=26+i*183
        s+=box(x,62,174,96)+label(x+15,108,f'{n:,}',36,'ink',700)+label(x+15,139,name,18)
    s+=label(32,199,'Monthly contributions',22,'ink',700)+label(928,199,'Last 12 months',16,anchor='end')
    months=Counter()
    for d,n in days.items(): months[d.year*12+d.month-1]+=n
    for i in range(12):
        key=last.year*12+last.month-12+i
        n=months[key]
        x=45+i*75
        h=round(107*n/max(1,max(months.values())))
        s+=box(x,351-max(3,h),44,max(3,h),'mint' if i==11 else 'blue' if n else 'line',4)+label(x+22,341-h,n,16,'ink',600,'middle')+label(x+22,377,date(key//12,key%12+1,1).strftime('%b'),16,anchor='middle')
    s+=box(26,401,908,72)+label(45,430,'All-time commits',16)+label(45,458,f"{stats['all']:,}",24,'ink',700)
    for x,key,title,c in [(262,'added','Lines added','mint'),(506,'removed','Lines removed','blue')]:
        s+=label(x,430,title,16)+label(x,458,f'{stats[key]:,}',23,c,700)
    s+=label(744,430,'Private / public',16)+label(744,458,f"{stats['private']} / {stats['public']}",23,'ink',700)
    s+=label(32,523,'Primary language',22,'ink',700)+label(496,523,'Share of code by size',22,'ink',700)
    s+=label(32,550,f'{sum(main.values())} classified repositories',16)+label(496,550,'Bytes across non-fork projects',16)
    colors=['#25bba8','#4d95f6','#a685f7','#f7ac54','#e7799f','#79bb67','#889bb5']
    for x,counter,total in [(32,main,sum(main.values())),(496,volume,stats['bytes'])]:
        entries=counter.most_common(6)
        entries.append(('Other',total-sum(v for k,v in entries)))
        for i,(k,n) in enumerate(entries):
            y=587+33*i
            s+=label(x,y,k,16 if len(k)<14 else 13,'ink')+box(x+154,y-11,185,9,'line')+box(x+154,y-11,round(185*n/max(1,max(counter.values()))),9,colors[i])+label(x+407,y,n if x==32 else f'{100*n/total:.1f}%',17,'ink',600,'end')
    s+=box(26,819,908,208)
    for x,series,length,title in [(46,hours,24,'Commits by hour  /  São Paulo'),(588,weekdays,7,'Commits by weekday')]:
        s+=label(x,857,title,20,'ink',700)
        step=21 if length==24 else 46
        for i in range(length):
            peak=max(series.values(),default=0)
            n=series[i]
            h=round(78*n/max(1,peak))
            xx=x+i*step
            s+=box(xx,975-max(3,h),step-6,max(3,h),'mint' if n and n==peak else 'blue' if n else 'line',3)
            if length==7 or i%3==0:s+=label(xx+step//2-3,1002,['Mo','Tu','We','Th','Fr','Sa','Su'][i] if length==7 else f'{i:02}',15,anchor='middle')
            if n and (length==7 or n==peak):s+=label(xx+step//2-3,966-h,n,14,'ink',600,'middle')
    svg('activity',1052,s)
    trail(days)

def trail(days):
    s=label(30,39,'02  /  CONTRIBUTION MAP',17,'mint',700,mono=True)+label(930,39,'52 weeks',16,anchor='end')
    dates=sorted(days)[-364:]
    points=[]
    active=[]
    for i,d in enumerate(dates):
        w,j=divmod(i,7)
        x=36+w*16+12*j
        y=164-w*1.35+9*j
        n=days[d]
        h=round(43*(n/max(1,max(days.values())))**.55) if n else 0
        s+=f'<path d="M{x} {y}l14 -1 10 7 -14 1z" fill="var(--line)"/>'
        if n:
            col='#3de4c6' if n>=7 else '#47b9f6' if n>=3 else '#4485f5'
            active.append((x+12,round(y-h+3,1)))
            points.append(f'<path d="M{x} {y}v-{h}l10 7v{h}z" fill="#18569b"/><path d="M{x+10} {y+7}v-{h}l14 -1v{h}z" fill="#2275ab"/><path d="M{x} {y-h}l14 -1 10 7 -14 1z" fill="{col}"/>')
    total=len(active)+1
    for i,p in enumerate(points):
        t=round(84*(i+1)/total,4)
        s+=f'<style>@keyframes eat{i}{{0%,{t}%{{opacity:1}}{t+.4}%,88%{{opacity:0}}96%,100%{{opacity:1}}}}</style><g style="animation:eat{i} 28s linear infinite">{p}</g>'
    path=[(-20,175)]+active+[(980,105),(990,105)]
    times=[round(.84*i/total,6) for i in range(total+1)]+[1]
    assert len(path)==len(times)
    for j in reversed(range(9)):
        s+=f'<circle class="moving" cx="0" cy="0" r="{6.3-j*.46}" fill="{"#ffb650" if j==0 else "#26bfaa"}" opacity="0"><animate attributeName="opacity" values="1;1" dur="28s" begin="{j*.075}s" repeatCount="indefinite"/><animateTransform attributeName="transform" type="translate" values="{";".join(f"{x} {y}" for x,y in path)}" keyTimes="{";".join(map(str,times))}" dur="28s" begin="{j*.075}s" repeatCount="indefinite"/></circle>'
    s+=label(32,265,dates[0].strftime('%b %Y'),16)+label(928,265,dates[-1].strftime('%b %Y'),16,anchor='end')
    for i,(c,t) in enumerate([('#4485f5','1–2'),('#47b9f6','3–6'),('#3de4c6','7+ contributions')]):
        s+=box(310+90*i,252,13,13,c,3)+label(331+90*i,265,t,16)
    svg('trail',287,s)

if __name__=='__main__': draw(*collect())


