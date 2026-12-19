"""Generate a synthetic CT phantom with no patient data."""
from pathlib import Path
import sys
import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import generate_uid, CTImageStorage, ExplicitVRLittleEndian

def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    study, frame = generate_uid(), generate_uid()
    y,x = np.ogrid[-128:128,-128:128]
    for series,step in enumerate((1,3),1):
        uid = generate_uid()
        for i,z in enumerate(range(90,-91,-step),1):
            pixels = np.full((256,256),-1000,dtype='<i2')
            ring = np.sqrt(x*x+y*y)
            pixels[(ring<111)&(abs(z)<80)] = 15
            pixels[(ring<111)&(ring>106)&(abs(z)<80)] = 470
            pixels[(ring<105)&(abs(z)%35<3)] = 60
            for j in range(10):
                a = j*np.pi/5+z*.007
                dist = np.hypot(x-78*np.cos(a),y-78*np.sin(a))
                pixels[(dist<8+j*.8)&(abs(z)<80)] = 900-j*140
            pixels[(ring<50)&(abs(z)<80)] = -150
            pixels[(ring<44)&(abs(z)<80)] = 50
            pixels[ring**2+(z%52-26)**2<21**2] = 720
            meta = FileMetaDataset()
            meta.TransferSyntaxUID = ExplicitVRLittleEndian
            meta.MediaStorageSOPClassUID = CTImageStorage
            meta.MediaStorageSOPInstanceUID = generate_uid()
            path = folder / f'{series}-{i:03}.dcm'
            d = FileDataset(str(path),{},file_meta=meta,preamble=bytes(128))
            d.SOPClassUID,d.SOPInstanceUID = CTImageStorage,meta.MediaStorageSOPInstanceUID
            d.StudyInstanceUID,d.SeriesInstanceUID,d.FrameOfReferenceUID = study,uid,frame
            d.SeriesNumber,d.InstanceNumber = series,i
            d.SeriesDescription = f'Synthetic phantom / {step} mm'
            d.Modality,d.PhotometricInterpretation = 'CT','MONOCHROME2'
            d.ImagePositionPatient,d.ImageOrientationPatient = [-128,-128,z],[1,0,0,0,1,0]
            d.PixelSpacing,d.SliceThickness = [1,1],step
            d.Rows=d.Columns=256
            d.BitsAllocated=d.BitsStored=16
            d.HighBit,d.SamplesPerPixel,d.PixelRepresentation=15,1,1
            d.WindowCenter,d.WindowWidth=100,1800
            d.RescaleIntercept,d.RescaleSlope=0,1
            d.PixelData=pixels.tobytes()
            d.save_as(path,enforce_file_format=True)

if __name__=='__main__':
    generate(Path(sys.argv[1] if len(sys.argv)>1 else 'demo-data'))
