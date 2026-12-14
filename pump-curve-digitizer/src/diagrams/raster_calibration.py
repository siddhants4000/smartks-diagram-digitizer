"""Prepare native raster chart images and calibrate reviewed pixel ticks.

No OCR, curve tracing or component-specific engineering formula is used here.
The user supplies printed tick values and measured pixel positions. Reuse the
same mathematical axis functions as the vector diagram workflow.
"""
import hashlib
import math
import fitz
import numpy as np
from .pdf import checked_page
from .axes import fit_axis, convert, invert


def native_chart(pdf_bytes, page_number, image_id):
    """Retrieve one displayed image by its one-based Step 18 image ID.

    Return RGB pixels at native resolution and provenance. A separate PDF
    soft mask is composited onto white so transparent areas match the page.
    Inline images and unusual colour/mask formats are refused, not guessed.
    """
    with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
        page = checked_page(doc, page_number)
        images = page.get_image_info(xrefs=True)
        if not isinstance(image_id, int) or not 1 <= image_id <= len(images):
            raise ValueError('Choose an image ID from the Step 18 report.')
        info = images[image_id-1]
        xref = info['xref']
        if not xref:
            raise ValueError('Inline image retrieval is not supported.')
        obj = doc.extract_image(xref)
        pix = fitz.Pixmap(doc, xref)
        if pix.colorspace is None or pix.colorspace.n != 3:
            raise ValueError('Only RGB native images are supported in this pilot.')
        # PyMuPDF may supply an opaque alpha channel on a base RGB image.
        # Non-opaque alpha plus a separate mask is outside this pilot scope.
        arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height,pix.width,pix.n)
        if pix.alpha and not np.all(arr[:,:,3] == 255):
            raise ValueError('Unsupported non-opaque base image alpha.')
        rgb = arr[:,:,:3].copy()
        mask_id = obj.get('smask', 0)
        if mask_id:
            mask = fitz.Pixmap(doc, mask_id)
            if (mask.width,mask.height,mask.n) != (pix.width,pix.height,1):
                raise ValueError('Unsupported soft mask dimensions or channels.')
            # KEY IMAGE PREPARATION: alpha blends source RGB with white.
            # No upscaling, smoothing or new curve information is introduced.
            alpha = np.frombuffer(mask.samples,np.uint8).reshape(pix.height,pix.width,1)/255.
            rgb = np.rint(rgb*alpha + 255*(1-alpha)).astype(np.uint8)
        png = fitz.Pixmap(fitz.csRGB,pix.width,pix.height,rgb.tobytes(),False).tobytes('png')
        meta = dict(pdf_page=page_number,image_id=image_id,xref=xref,soft_mask_xref=mask_id,
                    width_px=pix.width,height_px=pix.height,bbox_pdf=list(info['bbox']),
                    source_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
                    native_image_sha256=hashlib.sha256(obj['image']).hexdigest(),
                    prepared_image_sha256=hashlib.sha256(png).hexdigest(),
                    image_preparation='native RGB; soft mask composited onto white' if mask_id else 'native RGB')
        return png,meta


def calibrate_raster(png, meta, config):
    """Fit reviewed pixel/value pairs and check additional withheld ticks.

    Inputs: prepared PNG, source provenance, reviewed JSON configuration.
    Output: calibration report and native-size annotated overlay. All values
    stay in their printed units; pixel positions refer to the original image.
    """
    for key in ('source_sha256','pdf_page','image_id','width_px','height_px'):
        if config[key] != meta[key]:
            raise ValueError(f'Calibration configuration does not match image: {key}')
    if hashlib.sha256(png).hexdigest() != meta['prepared_image_sha256']:
        raise ValueError('Prepared PNG does not match its provenance.')
    rect = fitz.Rect(config['bounds_px'])
    if rect.is_empty or rect.is_infinite or not rect in fitz.Rect(0,0,meta['width_px']-1,meta['height_px']-1):
        raise ValueError('Invalid chart bounds.')
    axes = {}
    for direction, limits in [('x',(rect.x0,rect.x1)),('y',(rect.y0,rect.y1))]:
        spec = config[direction]
        pairs, checks = spec['fit_ticks'], spec['check_ticks']
        if not checks or not spec['source_label'].strip() or not spec['unit'].strip():
            raise ValueError('Provide source labels, units and withheld check ticks.')
        for pos,val in pairs+checks:
            if not math.isfinite(pos) or not math.isfinite(val) or not limits[0]-1 <= pos <= limits[1]+1:
                raise ValueError('Invalid tick position/value.')
        if set(p for p,_ in pairs) & set(p for p,_ in checks):
            raise ValueError('Check ticks must be excluded from the fit.')
        # KEY CALIBRATION: use the shared linear/logarithmic axis fitter.
        cal = fit_axis(pairs,direction,spec['scale'],min_ticks=3)
        residuals = []
        for pos,val in checks:
            predicted = float(convert(pos,cal))
            pixel_error = abs(float(invert(val,cal))-pos)
            residuals.append(dict(pixel=pos,printed_value=val,calibrated_value=predicted,
                                  absolute_error=abs(predicted-val),pixel_error=pixel_error,
                                  result='PASS' if pixel_error<=1.5 else 'REVIEW'))
        axes[direction] = dict(source_label=spec['source_label'],unit=spec['unit'],calibration=cal,
                               check_ticks=residuals,check_tolerance_px=1.5)
    report = dict(meta,source_filename=config['source_filename'],bounds_px=list(rect),axes=axes,
                  status='preliminary reviewed calibration',
                  checks_passed=sum(r['result']=='PASS' for a in axes.values() for r in a['check_ticks']),
                  checks_total=sum(len(a['check_ticks']) for a in axes.values()),
                  notes=['Tick positions and printed values manually reviewed; no automatic OCR.',
                         '1.5 pixel threshold is a chosen review criterion, not an accuracy estimate.',
                         'Held-out ticks check calibration only; no curve data extracted.',
                         'Source units preserved. SI conversion belongs to the numerical extraction stage.'])
    if report['checks_passed'] != report['checks_total']:
        report['status'] = 'calibration requires review'
    # Draw fit ticks in blue and held-out checks in green/red on a new page.
    # The source PNG and original PDF are unchanged. Render at 1 point/pixel.
    with fitz.open() as doc:
        page=doc.new_page(width=meta['width_px'],height=meta['height_px'])
        page.insert_image(page.rect,stream=png)
        page.draw_rect(rect,color=(.1,.45,.65),width=1)
        for direction,a in axes.items():
            for pos,_ in a['calibration']['ticks']:
                p=(pos,rect.y1) if direction=='x' else (rect.x0,pos)
                page.draw_circle(p,4,color=(.05,.25,.9),width=1.5)
            for check in a['check_ticks']:
                pos=check['pixel']; p=(pos,rect.y1) if direction=='x' else (rect.x0,pos)
                page.draw_circle(p,5,color=(.05,.65,.15) if check['result']=='PASS' else (.9,.1,.1),width=2)
        overlay=page.get_pixmap(alpha=False).tobytes('png')
    return report,overlay
