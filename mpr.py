from ui_lang import T
import cairo


# Display window center, width and independent 3D isosurface threshold.
PRESETS={T('Bone','Kaulai'):(350,1500,220),T('Soft tissue','Minkštieji audiniai'):(50,400,40),
         T('Lung','Plaučiai'):(-500,1500,-450),T('Vessels','Kraujagyslės'):(300,800,320),
         T('Spine','Stuburas'):(350,1500,160)}

from gi.repository import Gtk as G, Gdk, GLib, GdkPixbuf
from volume import *
from concurrent.futures import ThreadPoolExecutor

axes=[(0,1,2),(0,2,1),(1,2,0)]
names=[T('Axial','Ašinis'),T('Coronal','Koronarinis'),T('Sagittal','Sagitalinis'),T('3D surface','3D paviršius')]
colors=[(.26,.86,1),(.98,.75,.3),(.48,.92,.62),(.96,.84,.68)]
pool=ThreadPoolExecutor(1)

def measure(points,scale):
    p=np.asarray(points)*scale
    if len(p)==2:return f'{np.linalg.norm(p[1]-p[0]):.2f} mm'
    a,b=p[0]-p[1],p[2]-p[1]
    d=np.linalg.norm(a)*np.linalg.norm(b)
    if not d:return T('Coincident points','Taškai sutampa')
    return f'{np.degrees(np.arccos(np.clip(a@b/d,-1,1))):.1f}°'

def pix(a):
    if a.ndim==2:a=np.repeat(a[:,:,None],3,axis=2)
    h,w=a.shape[:2]
    return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(a.tobytes()),GdkPixbuf.Colorspace.RGB,False,8,w,h,3*w)

class MPR(G.Window):
    def __init__(self,parent,files):
        super().__init__(title=T('DICOM View 3D   /   MPR','DICOM   /   MPR ir 3D'))
        self.set_transient_for(parent)
        self.set_destroy_with_parent(True)
        self.set_default_size(1120,820)
        self.alive=True
        self.busy=False
        self.pending=False
        self.files=list(files)

        self.lateral=False
        self.scene=self.mesh=self.v=self.drag=None
        self.zoom=[1.]*3
        self.pan=np.zeros((3,2))
        self.pts=[]
        self.which=0
        self.result=''
        self.connect('destroy',self.close)
        body=G.Box(orientation=G.Orientation.VERTICAL,spacing=4,margin=6)
        self.add(body)
        self.controls=G.Box(orientation=G.Orientation.VERTICAL,spacing=4)
        body.add(self.controls)
        bar=G.Box(spacing=5)
        self.controls.add(bar)
        def button(text,cb):
            b=G.Button(label=text)
            b.connect('clicked',lambda *_:cb())
            bar.add(b)
            return b
        def combo(values):
            c=G.ComboBoxText()
            for s in values:c.append_text(s)
            c.set_active(0)
            bar.add(c)
            return c
        self.mode=combo([T('Cursor','Žymeklis'),T('Distance','Atstumas'),T('Angle','Kampas'),T('3D region','3D sritis')])
        self.mode.connect('changed',self.clear)
        self.window=combo(list(PRESETS))
        self.window.connect('changed',self.preset)
        button(T('Center','Centruoti'),self.center)
        button(T('Reset view','Atkurti vaizdą'),self.reset)
        button(T('PNG · 4 views','PNG · 4 langai'),lambda:self.save('png'))
        self.stl=button('STL · 3D',lambda:self.save('stl'))
        self.theme=G.CheckButton(label=T('Dark mode','Tamsi tema'))
        from gi.repository import GObject
        parent.theme.bind_property('active',self.theme,'active',GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
        bar.add(self.theme)
        self.stl.set_sensitive(False)
        bar=G.Box(spacing=5)
        self.controls.add(bar)
        bar.add(G.Label(label=T('3D threshold (HU)','3D slenkstis (HU)')))
        self.level=G.SpinButton.new_with_range(-1024,3071,1)
        self.level.set_value(PRESETS[T('Bone','Kaulai')][2])
        self.level.set_tooltip_text(T('Presets update automatically. Click Apply after manual changes.','3D tankio slenkstis. Režimas jį nustato automatiškai. Pakeitę ranka spauskite Taikyti.'))
        bar.add(self.level)
        self.build=button(T('Apply','Taikyti'),self.rebuild)
        self.all=button(T('Full volume','Visa sritis'),self.whole)
        self.focus=button(T('Spine region','Stuburo sritis'),self.spine)
        self.focus.set_tooltip_text(T('Crop around the cursor across all slices using the spine preset','Aplink žymeklį iškirpti 3D sritį per visą serijos ilgį'))
        button(T('Side view','Iš šono'),self.side)
        self.details=G.Label()
        bar.add(self.details)
        self.controls.set_sensitive(False)
        self.grid=G.Grid(column_homogeneous=True,row_homogeneous=True,column_spacing=3,row_spacing=3)
        body.pack_start(self.grid,True,True,0)
        self.areas=[]
        for i in range(4):
            a=G.DrawingArea()
            a.set_size_request(280,160)
            a.add_events(Gdk.EventMask.SCROLL_MASK|Gdk.EventMask.BUTTON_PRESS_MASK|Gdk.EventMask.BUTTON_RELEASE_MASK|Gdk.EventMask.POINTER_MOTION_MASK)
            for ev,cb in [('draw',self.draw),('button-press-event',self.press),('motion-notify-event',self.motion),('button-release-event',self.release),('scroll-event',self.scroll)]:
                a.connect(ev,cb,i)
            self.grid.attach(a,i%2,i//2,1,1)
            self.areas.append(a)
        self.note=G.Label(label=T('Loading CT slices and checking geometry…','Skaitomi KT pjūviai ir tikrinama geometrija…'))
        body.add(self.note)
        body.add(G.Label(label=T('Scroll to browse   ·   Ctrl + scroll to zoom   ·   Right drag to pan   ·   Drag in 3D to rotate   ·   For viewing only','Ratukas – pjūvis   ·   Ctrl + ratukas – mastelis   ·   Dešiniu – perkelti pjūvį   ·   3D – tempti ir sukti   ·   Tik peržiūrai')))
        self.show_all()
        pool.submit(load,self.files).add_done_callback(lambda f:GLib.idle_add(self.loaded,f))

    def close(self,*_):
        self.alive=False
        if self.scene:self.scene.win.Finalize()

    def loaded(self,f):
        if not self.alive:return
        try:self.v,self.s=f.result()
        except Exception as e:self.note.set_text(str(e));return
        self.size=np.array(self.v.shape[::-1])
        self.pos=self.size//2
        self.focus.set_label(T('Crop at cursor','Sritis ties žymekliu'))
        self.controls.set_sensitive(True)
        self.whole()

    def preset(self,*_):
        self.level.set_value(PRESETS[self.window.get_active_text()][2])
        if self.v is not None:self.rebuild()

    def side(self):
        self.lateral=True
        if self.mesh:
            self.scene.home(True)
            self.areas[3].queue_draw()

    def spine(self):

        x,y=self.pos[:2]
        dx,dy=np.ceil([32,23]/self.s[:2]).astype(int)
        self.roi=(max(0,x-dx),max(0,y-dy),min(self.size[0],x+dx+1),min(self.size[1],y+dy+1))
        self.lateral=True
        self.mode.set_active(0)
        self.clear()
        self.center()
        if self.window.get_active_text()==T('Spine','Stuburas'):self.preset()
        else:self.window.set_active(list(PRESETS).index(T('Spine','Stuburas')))

    def whole(self):
        self.lateral=False
        self.roi=(0,0,*self.size[:2])
        self.rebuild()

    def rebuild(self):
        if self.busy:
            self.pending=True
            self.redraw()
            return
        self.busy=True
        self.mesh=None
        self.hu=self.level.get_value_as_int()
        self.stl.set_sensitive(False)
        self.build.set_sensitive(False)
        self.all.set_sensitive(False)
        self.level.set_sensitive(False)
        self.details.set_text(T('Building 3D surface…','Kuriamas 3D modelis…'))
        self.redraw()
        pool.submit(surface,self.v,self.s,self.hu,self.roi).add_done_callback(lambda f:GLib.idle_add(self.built,f))

    def built(self,f):
        if not self.alive:return
        self.busy=False
        if self.pending:
            self.pending=False
            self.rebuild()
            return
        for w in (self.build,self.all,self.level):w.set_sensitive(True)
        if f.exception() or not f.result().GetNumberOfCells():
            self.details.set_text(T('No surface found. Try another threshold.','Paviršiaus nėra. Pakeiskite slenkstį.'))
            return
        self.mesh=f.result()
        if not self.scene:self.scene=Scene()
        self.scene.set(self.mesh,self.lateral)
        self.details.set_text(T(f'{self.hu} HU   ·   {self.mesh.GetNumberOfCells():,} triangles',f'{self.hu} HU   ·   {self.mesh.GetNumberOfCells():,} trikampių'))
        self.stl.set_sensitive(True)
        self.areas[3].queue_draw()

    def center(self):
        for i,(u,b,k) in enumerate(axes):
            area=self.areas[i]
            w,h=area.get_allocated_width(),area.get_allocated_height()
            o,s=self.transform(i,w,h)
            self.pan[i]+=np.array([w,h])/2-o-s*(self.pos[[u,b]]+.5)
        self.redraw()

    def reset(self):
        self.zoom=[1.]*3
        self.pan[:]=0
        self.pos=self.size//2
        self.lateral=False
        if self.mesh:self.scene.home()
        self.clear()
        self.areas[3].queue_draw()

    def clear(self,*_):
        self.pts=[]
        self.result=''
        self.redraw()

    def redraw(self,*_):
        if self.v is None:return
        for a in self.areas[:3]:a.queue_draw()
        if self.busy:self.areas[3].queue_draw()
        self.note.set_text(self.result or [T('Click a slice to align all three views.','Spustelėkite pjūvį, kad kiti langai rodytų tą patį tašką.'),T('Select two points on one slice.','Pažymėkite du taškus tame pačiame pjūvyje.'),T('Select three points. The second point is the vertex.','Pažymėkite tris taškus. Antrasis yra kampo viršūnė.'),T('Drag a rectangle in the axial view to crop all slices.','Ašiniame vaizde apibrėžkite stačiakampį. Jis apims visus pjūvius.')][self.mode.get_active()])

    def transform(self,i,w,h):
        ax=list(axes[i][:2])
        length=self.size[ax]*self.s[ax]
        k=min(w/length[0],h/length[1])*self.zoom[i]
        return (np.array([w,h])-length*k)/2+self.pan[i],self.s[ax]*k

    def draw(self,a,c,i):
        self.paint(c,i,a.get_allocated_width(),a.get_allocated_height())

    def paint(self,c,i,w,h):
        c.set_source_rgb(.035,.05,.07)
        c.paint()
        title=names[i]
        if self.v is not None and i<3:
            u,b,k=axes[i]
            x,y,z=self.pos
            arr=(self.v[z],self.v[:,y,:],self.v[:,:,x])[i]
            center,width,_=PRESETS[self.window.get_active_text()]
            img=pix(np.clip((arr.astype('f')-center)*255/width+127.5,0,255).astype('uint8'))
            o,s=self.transform(i,w,h)
            c.save()
            c.translate(*o)
            c.scale(*s)
            Gdk.cairo_set_source_pixbuf(c,img,0,0)
            c.get_source().set_extend(cairo.EXTEND_PAD)
            c.rectangle(0,0,arr.shape[1],arr.shape[0])
            c.fill()
            c.restore()
            title+=f'   {self.pos[k]+1} / {self.size[k]}'
            p=o+(self.pos[[u,b]]+.5)*s
            c.set_line_width(1)
            for j in range(2):
                c.set_source_rgba(*colors[2-(u,b)[j]],.72)
                c.move_to(*( (p[0],0) if j==0 else (0,p[1]) ))
                c.line_to(*( (p[0],h) if j==0 else (w,p[1]) ))
                c.stroke()
            c.set_source_rgb(1,.82,.22)
            c.set_line_width(2)
            if i==0 and self.roi!=(0,0,*self.size[:2]):
                x,y,X,Y=self.roi
                c.rectangle(*(o+s*[x,y]),*((np.array([X,Y])-[x,y])*s))
                c.stroke()
            if self.which==i and self.pts:
                points=o+(np.array(self.pts)+.5)*s
                if self.mode.get_active()==3 and len(points)==2:
                    c.rectangle(*points[0],*(points[1]-points[0]))
                    c.stroke()
                else:
                    for q in points:c.line_to(*q)
                    c.stroke()
                    for q in points:
                        c.arc(*q,4,0,6.284)
                        c.fill()
                    title+='   '+self.result
            c.set_font_size(13)
            for txt,xx,yy in [(T('R','D') if i!=2 else T('A','Pr'),8,h/2),(T('L','K') if i!=2 else T('P','Už'),w-24,h/2),(T('A','Pr') if i==0 else T('S','V'),w/2,18),(T('P','Už') if i==0 else T('I','A'),w/2,h-8)]:
                c.move_to(xx,yy)
                c.show_text(txt)
        elif i==3 and self.mesh:
            Gdk.cairo_set_source_pixbuf(c,pix(self.scene.pixels(w,h)),0,0)
            c.paint()
            title+=f'   {self.hu} HU'
        c.set_source_rgba(.02,.04,.06,.85)
        c.rectangle(0,0,len(title)*8+24,26)
        c.fill()
        c.set_source_rgb(*colors[i])
        c.set_font_size(13)
        c.move_to(9,18)
        c.show_text(title)

    def point(self,a,e,i):
        o,s=self.transform(i,a.get_allocated_width(),a.get_allocated_height())
        return np.clip(np.floor(([e.x,e.y]-o)/s).astype(int),0,self.size[list(axes[i][:2])]-1)

    def press(self,a,e,i):
        if self.v is None:return
        self.drag=(i,e.button,e.x,e.y)
        if i==3 or e.button!=1:return
        mode=self.mode.get_active()
        p=self.point(a,e,i)
        if mode==0:
            self.pos[list(axes[i][:2])]=p
        elif mode==3:
            if i!=0 or self.busy:return
            self.which=0
            self.pts=[p]
        else:
            if self.which!=i or len(self.pts)==mode+1:self.clear()
            self.which=i
            self.pts.append(p)
            if len(self.pts)==mode+1:self.result=measure(self.pts,self.s[list(axes[i][:2])])
        self.redraw()

    def motion(self,a,e,i):
        if not self.drag or self.drag[0]!=i:return
        _,btn,x,y=self.drag
        dx,dy=e.x-x,e.y-y
        self.drag=(i,btn,e.x,e.y)
        if i==3:
            if self.mesh:
                cam=self.scene.cam
                cam.Azimuth(-dx*.55)
                cam.Elevation(dy*.55)
                cam.OrthogonalizeViewUp()
                a.queue_draw()
        elif btn==3:
            self.pan[i]+=[dx,dy]
            a.queue_draw()
        elif btn==1 and self.mode.get_active()==0:
            self.pos[list(axes[i][:2])]=self.point(a,e,i)
            self.redraw()
        elif btn==1 and i==0 and self.mode.get_active()==3 and self.pts:
            self.pts=self.pts[:1]+[self.point(a,e,i)]
            a.queue_draw()

    def release(self,a,e,i):
        self.drag=None
        if i==0 and self.mode.get_active()==3 and self.pts and not self.busy:
            p,q=self.pts[0],self.point(a,e,i)
            self.pts=[]
            if min(abs(p-q))>=5:
                self.roi=(*np.minimum(p,q),*(np.maximum(p,q)+1))
                self.mode.set_active(0)
                self.rebuild()
            else:self.redraw()

    def scroll(self,a,e,i):
        if self.v is None:return
        n=1 if e.direction==Gdk.ScrollDirection.DOWN else -1
        if i==3:
            if self.mesh:self.scene.cam.Zoom(1.13**-n)
        elif e.state&Gdk.ModifierType.CONTROL_MASK:
            self.zoom[i]=np.clip(self.zoom[i]*1.15**-n,.3,15)
        else:
            k=axes[i][2]
            self.pos[k]=np.clip(self.pos[k]+n,0,self.size[k]-1)
            if self.which==i:self.clear()
            self.redraw()
        a.queue_draw()
        return True

    def png(self,path):
        w,h=self.areas[0].get_allocated_width(),self.areas[0].get_allocated_height()
        surf=cairo.ImageSurface(cairo.FORMAT_RGB24,2*w,2*h)
        c=cairo.Context(surf)
        for i in range(4):
            c.save()
            c.translate(i%2*w,i//2*h)
            c.rectangle(0,0,w,h)
            c.clip()
            self.paint(c,i,w,h)
            c.restore()
        surf.write_to_png(path)

    def save(self,ext):
        d=G.FileChooserDialog(title=T('Save ','Įrašyti ')+ext.upper(),parent=self,action=G.FileChooserAction.SAVE)
        d.add_buttons(T('Cancel','Atšaukti'),G.ResponseType.CANCEL,T('Save','Įrašyti'),G.ResponseType.OK)
        d.set_current_name('DICOM.'+ext)
        d.set_do_overwrite_confirmation(True)
        if d.run()==G.ResponseType.OK:
            path=d.get_filename()
            try:
                if ext=='png':self.png(path)
                else:save_stl(self.mesh,path)
                self.note.set_text(T('Saved to ','Įrašyta į ')+path)
            except Exception as e:self.note.set_text(str(e))
        d.destroy()
