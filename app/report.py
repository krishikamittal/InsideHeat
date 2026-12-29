import io
from xml.sax.saxutils import escape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate,Paragraph,Image
from reportlab.lib.utils import ImageReader
def build(home,result,photos):
    st=getSampleStyleSheet(); out=io.BytesIO(); story=[]; m=result["summary"]
    def add(t,s="Heading3"): story.append(Paragraph(escape(str(t).replace("₹","Rs ")),st[s]))
    add("Heat report for "+home["name"],"Title")
    add(f"On a hot summer day your home may be: {m['level']}","Heading1")
    add(f"Outside about {m['outside']} °C. Inside about {m['inside']} °C.")
    add(m.get("basis",""),"BodyText")
    add("Why","Heading2")
    for x in m["why"]: add("• "+x)
    add("What you can do","Heading2")
    for i,a in enumerate(m["actions"],1): add(f"{i}. {a['title']}. About {a['cooler']} °C cooler. Cost about {a['cost']}.")
    if photos: add("Your photos","Heading2")
    for path,note in photos:
        w,h=ImageReader(str(path)).getSize(); k=min(250/w,250/h)
        story.append(Image(str(path),w*k,h*k)); add(note)
    add("These are rough guesses, not measurements or price quotes. Ask a local expert before doing building or electrical work.","BodyText")
    SimpleDocTemplate(out).build(story); return out.getvalue()
