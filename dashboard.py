from collections import Counter
from pathlib import Path
from html import escape
from datetime import date, timedelta
import os, json, urllib.request

def query(q,**variables):
    body=json.dumps(dict(query=q,variables=variables)).encode()
    req=urllib.request.Request("https://api.github.com/graphql",body,{"Authorization":"Bearer "+os.environ["PROFILE_TOKEN"],"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=40) as response:
        data=json.load(response)
    if data.get("errors"): raise RuntimeError("Check profile token permissions")
    return data["data"]["viewer"]

def authored(start):
    user=query("{viewer{id}}")['id']
    cursor=None
    commits=prs=0
    while True:
        repos=query("""query($cursor:String,$uid:ID!,$since:GitTimestamp!){viewer{
          repositories(first:15,after:$cursor,ownerAffiliations:[OWNER],isFork:false){
            nodes{
              defaultBranchRef{target{... on Commit{history(first:1,author:{id:$uid},since:$since){totalCount}}}}
              pullRequests(first:100,orderBy:{field:CREATED_AT,direction:DESC}){
                nodes{createdAt author{login}} pageInfo{hasNextPage}
              }
            } pageInfo{hasNextPage endCursor}
          }
        }}""",cursor=cursor,uid=user,since=start+'T00:00:00Z')['repositories']
        for item in repos['nodes']:
            branch=item['defaultBranchRef']
            if branch:
                commits+=branch['target']['history']['totalCount']
            requests=item['pullRequests']
            if requests['pageInfo']['hasNextPage'] and requests['nodes'][-1]['createdAt'][:10]>=start:
                raise RuntimeError('PR pagination required. Keeping previous charts.')
            prs+=sum(1 for pr in requests['nodes'] if pr['createdAt'][:10]>=start and (pr['author'] or {}).get('login')=='VBaldochi')
        if not repos['pageInfo']['hasNextPage']: break
        cursor=repos['pageInfo']['endCursor']
    return commits,prs

def collect():
    cursor=None
    languages=Counter()
    total=private=0
    while True:
        result=query("""query($cursor:String){viewer{login repositories(first:100,after:$cursor,ownerAffiliations:[OWNER]){nodes{name isPrivate primaryLanguage{name}} pageInfo{hasNextPage endCursor}}}}""",cursor=cursor)
        assert result["login"]=="VBaldochi"
        repos=result["repositories"]
        for r in repos["nodes"]:
            if r["name"].lower()=="vbaldochi": continue
            total+=1
            private+=r["isPrivate"]
            if r["primaryLanguage"]: languages[r["primaryLanguage"]["name"]]+=1
        if not repos["pageInfo"]["hasNextPage"]: break
        cursor=repos["pageInfo"]["endCursor"]
    if not private: raise RuntimeError("Private metadata unavailable. Keeping previous snapshot.")
    c=query("""{viewer{contributionsCollection{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}""")["contributionsCollection"]
    days={date.fromisoformat(d["date"]):d["contributionCount"] for w in c["contributionCalendar"]["weeks"] for d in w["contributionDays"]}
    commits,prs=authored(min(days).isoformat())
    print(f"Profile totals: {commits} commits, {prs} pull requests, {sum(days.values())} contributions")
    # Reject partial API data while the verified sample is inside the rolling window.
    if min(days) <= date(2026,1,1) and max(days) >= date(2026,12,29):
        if commits < 210 or prs < 5:
            raise RuntimeError("Incomplete contribution totals. Check read permissions.")
    return languages,total,commits,prs,days

def draw(languages,total,commits,prs,days):
    end=max(days)
    cur=best=0
    for day in sorted(days):
        cur=cur+1 if days[day] else 0
        best=max(cur,best)
    cyan="#51e4db"
    light="#eaf4ff"
    gray="#a3b8cf"
    colors=[cyan,"#56afff","#9b97ff","#fbb975","#fa8ca7","#91d88f","#7490ab"]
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 480" font-family="Arial,sans-serif"><rect width="960" height="480" rx="20" fill="#0a1423"/>']
    def text(x,y,value,size=16,color=gray,weight=400,anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')
    def rect(x,y,w,h,color):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{color}"/>')
    text(32,38,"GITHUB   /   PAST YEAR",16,cyan,700)
    text(928,38,end.strftime("%d %b %Y"),16,gray,400,"end")
    for i,(v,k) in enumerate([(commits,"Commits"),(prs,"Pull requests"),(sum(days.values()),"Contributions"),(best,"Best streak · days"),(total,"Other repositories")]):
        x=32+i*182
        text(x,87,v,36,light,700)
        text(x,112,k,17)
    rect(32,137,896,1,"#273950")
    text(32,174,"PRIMARY LANGUAGE",16,cyan,700)
    text(32,199,f"{sum(languages.values())} repositories with a detected language")
    entries=languages.most_common(6)
    entries.append(("Other",sum(languages.values())-sum(v for _,v in entries)))
    for i,(k,v) in enumerate(entries):
        y=218+28*i
        text(32,y+13,k,16,light)
        rect(158,y+3,206,9,"#20334a")
        rect(158,y+3,round(206*v/max(languages.values())),9,colors[i])
        text(401,y+13,v,17,light,700,"end")
    text(466,174,"ACTIVITY",16,cyan,700)
    text(466,199,"Contributions per four weeks · oldest to newest")
    bars=[sum(days.get(end-timedelta(days=i),0) for i in range(j*28,j*28+28)) for j in reversed(range(13))]
    for i,n in enumerate(bars):
        h=round(132*n/max(1,max(bars)))
        x=466+i*36
        rect(x,377-max(3,h),25,max(3,h),cyan if n==max(bars) else "#438cef" if n else "#273950")
        if n: text(x+12,368-h,n,14,light,400,"middle")
    text(466,401,"52 weeks ago",14)
    text(923,401,"Latest",14,gray,400,"end")
    text(32,443,"Commits on default branches and pull requests I authored in my own non-fork repositories.",15)
    text(32,464,"Contributions follow the GitHub calendar and include private activity.",15)
    Path("activity.svg").write_text("".join(svg)+"</svg>",encoding="utf8")
    start=min(days)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 140"><rect width="960" height="140" rx="16" fill="#0a1423"/>']
    coords=[]
    for i in range((end-start).days+1):
        x,y=19+17*(i//7),12+17*(i%7)
        n=days.get(start+timedelta(days=i),0)
        rect(x,y,13,13,["#182b42","#225fa5","#369ff2",cyan][(n>0)+(n>=4)+(n>=8)])
        if n: coords.append((x+6,y+6))
    if coords:
        path="M0 70 "+" ".join(f"L{x} {y}" for x,y in coords)+" L960 70"
        for i in range(8):
            svg.append(f'<circle cx="-20" r="{7-i*.55}" fill="{light if not i else cyan}"><animateMotion path="{path}" dur="22s" begin="{-1+i*.065}s" repeatCount="indefinite" calcMode="paced"/><animate attributeName="cx" values="0;0" dur="22s" repeatCount="indefinite"/></circle>')
    Path("trail.svg").write_text("".join(svg)+"</svg>",encoding="utf8")

if __name__=="__main__": draw(*collect())
