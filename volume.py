from ui_lang import T
import numpy as np
import pydicom
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.vtkFiltersCore import vtkFlyingEdges3D
from vtkmodules.vtkImagingGeneral import vtkImageGaussianSmooth
from vtkmodules.vtkIOGeometry import vtkSTLWriter
from vtkmodules.vtkRenderingCore import vtkRenderer, vtkActor, vtkPolyDataMapper, vtkWindowToImageFilter
from vtkmodules.vtkRenderingOpenGL2 import vtkXOpenGLRenderWindow

def load(files):
    records=[]
    for _,p,_ in files:
        a=pydicom.dcmread(p,stop_before_pixels=True)
        if (a.Modality!='CT' or a.PhotometricInterpretation!='MONOCHROME2'
            or not np.allclose(a.get('ImageOrientationPatient',[0]*6),[1,0,0,0,1,0],atol=.0001)
            or not a.get('PixelSpacing') or not a.get('ImagePositionPatient')):
            raise ValueError(T('Select an axial CT series with spatial coordinates.','Pasirinkite ašinę KT seriją su erdvinėmis koordinatėmis.'))
        records.append((float(a.ImagePositionPatient[2]),p,a))
    records.sort(reverse=True)
    if len(records)<3:raise ValueError(T('Too few slices','Per mažai pjūvių'))
    z,p,r=records[0]
    dz=-np.diff([t[0] for t in records])
    if dz.min()<=0 or not np.allclose(dz,dz.mean(),atol=.01):
        raise ValueError(T('Uneven slice spacing','Netolygūs atstumai tarp pjūvių'))
    for _,_,a in records:
        if ((a.Rows,a.Columns,a.get('FrameOfReferenceUID'))!=(r.Rows,r.Columns,r.get('FrameOfReferenceUID'))
            or not np.allclose(a.PixelSpacing,r.PixelSpacing)
            or not np.allclose(a.ImagePositionPatient[:2],r.ImagePositionPatient[:2],atol=.01)):
            raise ValueError(T('Inconsistent slice geometry','Nesutampa pjūvių geometrija'))
    if len(records)*r.Rows*r.Columns>170000000:raise ValueError(T('Series too large','Per didelė serija'))
    v=np.empty((len(records),r.Rows,r.Columns),dtype=np.int16)
    for i,(_,p,_) in enumerate(records):
        a=pydicom.dcmread(p)
        v[i]=np.rint(a.pixel_array.astype('f')*float(a.RescaleSlope)+float(a.RescaleIntercept)).clip(-32768,32767)
    return v,np.array([float(r.PixelSpacing[1]),float(r.PixelSpacing[0]),dz.mean()])

def surface(v,spacing,level,roi):
    x,y,X,Y=roi
    # VTK axes are patient left, posterior, superior. Origin is local to volume.
    a=np.ascontiguousarray(v[::-1,y:Y,x:X])
    data=vtkImageData()
    data.SetDimensions(*a.shape[::-1])
    data.SetSpacing(*spacing)
    data.SetOrigin(x*spacing[0],y*spacing[1],0)
    data.GetPointData().SetScalars(numpy_to_vtk(a.ravel(),deep=False))
    smooth=vtkImageGaussianSmooth()
    smooth.SetInputData(data)
    smooth.SetStandardDeviations(*(.5/spacing))
    smooth.SetRadiusFactors(2,2,2)
    iso=vtkFlyingEdges3D()
    iso.SetInputConnection(smooth.GetOutputPort())
    # Halfway between integer samples avoids zero-area triangles at exact HU values.
    iso.SetValue(0,level-0.5)
    iso.ComputeScalarsOff()
    iso.Update()
    return iso.GetOutput()

def save_stl(poly,path):
    writer=vtkSTLWriter()
    writer.SetInputData(poly)
    writer.SetFileTypeToBinary()
    writer.SetFileName(str(path))
    if not writer.Write() or writer.GetErrorCode():raise IOError(T('STL write error','STL įrašymo klaida'))

class Scene:
    def __init__(self):
        self.win=vtkXOpenGLRenderWindow()
        self.win.SetOffScreenRendering(1)
        self.win.SetMultiSamples(0)
        self.ren=vtkRenderer()
        self.ren.SetBackground(.035,.05,.07)
        self.win.AddRenderer(self.ren)
        self.mapper=vtkPolyDataMapper()
        self.mapper.ScalarVisibilityOff()
        self.actor=vtkActor()
        self.actor.SetMapper(self.mapper)
        self.actor.GetProperty().SetColor(1,.87,.7)
        self.actor.GetProperty().SetAmbient(.18)
        self.ren.AddActor(self.actor)
        self.cam=self.ren.GetActiveCamera()
        self.cam.ParallelProjectionOn()

    def set(self,mesh,lateral=False):
        self.mapper.SetInputData(mesh)
        self.home(lateral)

    def home(self,lateral=False):
        self.cam.SetFocalPoint(0,0,0)
        self.cam.SetPosition(*((-1,-.28,0) if lateral else (0,-1,0)))
        self.cam.SetViewUp(0,0,1)
        self.win.SetSize(400,400)
        self.ren.ResetCamera()
        self.cam.Zoom(.93)
        self.aspect=1.

    def pixels(self,w,h):
        # Keep the full bounding sphere visible even in narrow windows.
        aspect=max(1.,h/max(1,w))
        self.cam.SetParallelScale(self.cam.GetParallelScale()*aspect/self.aspect)
        self.aspect=aspect
        self.win.SetSize(w,h)
        self.ren.ResetCameraClippingRange()
        self.win.Render()
        f=vtkWindowToImageFilter()
        f.SetInput(self.win)
        f.ReadFrontBufferOff()
        f.ShouldRerenderOff()
        f.Update()
        return vtk_to_numpy(f.GetOutput().GetPointData().GetScalars()).reshape(h,w,3)[::-1].copy()
