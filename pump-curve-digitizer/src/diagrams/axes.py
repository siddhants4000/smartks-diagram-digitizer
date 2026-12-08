"""Axis calibration shared across component types."""
import numpy as np

# Inputs: matched coordinate/value tick pairs and axis direction. Output: slope, intercept,
# maximum residual and source tick pairs, or an error if the calibration is ambiguous.
def fit_linear_axis(ticks, axis):
    """Fit a linear coordinate-to-value mapping and check all observed ticks.

    Require three or more distinct printed ticks, correct axis direction and
    small residuals. These residuals check calibration, not measurement accuracy.
    """
    # Require at least three distinct tick positions and reject conflicting values at one
    # position. This conservative rule is a known source of failures on sparse charts.
    if len(ticks) < 3 or len({p for p,v in ticks}) != len(ticks):
        raise ValueError(f'{axis}: insufficient or conflicting tick labels')
    # Separate the PDF positions from the engineering values into two arrays. polyfit fits a
    # straight line value = a*position + b using all matched ticks.
    x, y = np.array(ticks).T
    a,b = np.polyfit(x,y,1)
    # Measure the largest absolute residual between fitted and printed values. Reject a residual
    # over 0.2% of tick span or a wrong-sign slope (PDF y increases downward).
    error = float(np.max(abs(a*x+b-y)))
    span = float(np.ptp(y))
    if span <= 0 or error > .002*span or (a <= 0 if axis=='x' else a >= 0):
        raise ValueError(f'{axis}: printed ticks do not support a consistent linear calibration')
    # Keep the fitted parameters and original tick pairs for the numerical extractor and audit;
    # residual is not an overall uncertainty estimate.
    return {'slope':float(a),'intercept':float(b),'max_tick_residual':error,'ticks':ticks}



def fit_axis(ticks, axis, scale='linear', min_ticks=3):
    """Fit (PDF coordinate, physical value) pairs for one chosen axis scale.

    Log axes use log10(value). With only two confirmed ticks, the residual
    cannot independently validate the scale. Three or more are preferred.
    """
    if axis not in ('x','y') or scale not in ('linear','log10'):
        raise ValueError('Choose x/y and linear/log10 axes.')
    arr=np.asarray(ticks,dtype=float)
    if arr.ndim!=2 or arr.shape[1]!=2 or len(arr)<min_ticks or min_ticks<2:
        raise ValueError('Not enough confirmed tick pairs.')
    if not np.isfinite(arr).all() or len(set(arr[:,0]))!=len(arr):
        raise ValueError('Non-finite or conflicting tick coordinates.')
    if scale=='log10' and np.any(arr[:,1]<=0):
        raise ValueError('Logarithmic ticks must be positive.')
    # KEY CALIBRATION: fit values in linear or logarithmic coordinate space.
    x=arr[:,0]; values=arr[:,1] if scale=='linear' else np.log10(arr[:,1])
    a,b=np.polyfit(x,values,1)
    span=float(np.ptp(values)); error=float(np.max(abs(a*x+b-values)))
    if span<=0 or error>.002*span or (a<=0 if axis=='x' else a>=0):
        raise ValueError('Ticks do not support the selected scale/direction.')
    return dict(scale=scale,slope=float(a),intercept=float(b),max_tick_residual=error,
                residual_space=scale,ticks=arr.tolist(),tick_count=len(arr))


def convert(coordinates, calibration):
    """Return engineering values for scalar/array PDF coordinates.

    Legacy linear fits have no scale field. For log10, undo the logarithm
    after applying the fitted straight-line mapping.
    """
    # KEY DATA GENERATION: coordinates become actual axis quantities here.
    z=calibration['slope']*coordinates+calibration['intercept']
    scale=calibration.get('scale','linear')
    if scale=='linear': return z
    if scale=='log10': return np.power(10.,z)
    raise ValueError('Unknown axis scale.')


def invert(values, calibration):
    """Return PDF coordinates from engineering values for visual checks."""
    scale=calibration.get('scale','linear')
    values=np.asarray(values,dtype=float)
    if scale=='log10':
        if np.any(values<=0): raise ValueError('Log values must be positive.')
        values=np.log10(values)
    elif scale!='linear': raise ValueError('Unknown axis scale.')
    return (values-calibration['intercept'])/calibration['slope']
