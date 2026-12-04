import os
import numpy as np
import scipy
from scipy.fft import fft, fftfreq
import scipy.constants as c
import re, glob
import matplotlib as mpl
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit
from scipy import signal
import scipy.fft as sfft
import scipy.interpolate as spi
import pandas as pd
from typing import Literal
import h5py as h5

# Plot style of the preview image (publication style)
PUBLICATION_STYLE = {
    'text.usetex': False,
    'text.latex.preamble': '',
    'font.family': 'sans-serif',
    'font.sans-serif': ['Arial', 'Helvetica', 'DejaVu Sans'],
    'axes.labelsize': 10,
    'xtick.labelsize': 8,
    'ytick.labelsize': 8,
    'axes.linewidth': 0.5,
    'lines.linewidth': 1.5,
    'lines.markersize': 5,
    'xtick.major.width': 0.5,
    'ytick.major.width': 0.5,
    'figure.dpi': 300,
}
OKABE_ITO_BLUE = '#0072B2'
PREVIEW_FIGSIZE = (3.5, 6.5)   # inches: two square 3.5-inch panels stacked

# (Other functions remain unchanged ...)
# ----------------------------------------------------------------
# Clean up the time decay axis remove first point, remove zeros
def cleaning_zeros(interferogram_map, time):  # Stand Alone
    interferogram_map = np.roll(interferogram_map, -1, axis=1)
    mask = np.max(np.argmax(interferogram_map[:, ::-1][:, 1:] > 1e-3, axis=1))
    limit = time.size - mask - 2
    interferogram_map = interferogram_map[:, :limit]
    time = time[:limit]
    return interferogram_map, time

def get_ZPD_pos(data, method="max"):  # called in bg_correction
    if method == "max":
        return np.argmax(data)
    if method == "zero":
        return np.argmin(np.abs(data))
    if method == "absmax":
        return np.argmax(np.abs(data))
    return np.argmax(data)

def bg_correction(interferogram_map, method='linear', bi=False):  # Stand Alone
    if bi != True:
        return signal.detrend(interferogram_map, axis=0, type=method)
    total_ifg = np.sum(interferogram_map, axis=1)
    ZPD_pos = get_ZPD_pos(total_ifg)
    return signal.detrend(interferogram_map, axis=0, type=method, bp=[ZPD_pos])

def apodization_function(pos, interferogram, method: Literal[
        'Boxcar', 'Triangular', 'Happ-Genzel', 'Cosine', 'Lorentz',
        'Gaussian', 'Blackman-Harris-3', 'Blackman-Harris-4',
        'BC', 'TR', 'HG', 'CS', 'LT', 'GS', 'BH3', 'BH4'
    ] = "BH3", width=None, ZPD: Literal["Max", "Zero"] = "Max"):
    if width is None:
        width = np.max(pos)
    if ZPD == "Max":
        ZPD_pos = pos[np.argmax(interferogram)]
    else:
        ZPD_pos = pos[np.argmin(np.abs(pos))]
    x = (pos - ZPD_pos) / width

    method_abbreviations = {
        'BC': 'Boxcar',
        'TR': 'Triangular',
        'HG': 'Happ-Genzel',
        'CS': 'Cosine',
        'LT': 'Lorentz',
        'GS': 'Gaussian',
        'BH3': 'Blackman-Harris-3',
        'BH4': 'Blackman-Harris-4'
    }
    if method in method_abbreviations:
        method = method_abbreviations[method]

    if method == 'Boxcar':
        apodization = np.ones_like(pos)
    elif method == 'Triangular':
        apodization = 1 - np.abs(x)
    elif method == 'Happ-Genzel':
        apodization = 0.54 + 0.46 * np.cos(np.pi * x)
    elif method == 'Cosine':
        apodization = np.cos(np.pi / 2 * x)
    elif method == 'Lorentz':
        apodization = np.exp(-np.abs(x))
    elif method == 'Gaussian':
        apodization = np.exp(-np.square(2.24 * x))
    elif method == 'Blackman-Harris-3':
        apodization = 0.42323 + 0.49755 * np.cos(np.pi * x) + 0.07922 * np.cos(2 * np.pi * x)
    elif method == 'Blackman-Harris-4':
        apodization = 0.35875 + 0.48829 * np.cos(np.pi * x) + 0.14128 * np.cos(2 * np.pi * x) + 0.01168 * np.cos(3 * np.pi * x)
    apodization[np.abs(x) >= 1] = 0
    return apodization

def apodization_correction(pos, interferogram_map, **kwargs):
    total_ifg = np.sum(interferogram_map, axis=1)
    apodization_curve = apodization_function(pos, total_ifg, **kwargs)
    return interferogram_map * apodization_curve[:, np.newaxis], apodization_curve

def asymmetric_interferogram_correction(interferogram_map, method="poly", ZPD_index=None):
    if len(interferogram_map.shape) > 1:
        total_Interferogram = np.sum(interferogram_map, axis=1)
    else:
        total_Interferogram = interferogram_map
    if ZPD_index is None:
        ZPD_index = get_ZPD_pos(total_Interferogram)

    ramp = np.ones([total_Interferogram.size])
    if method == "ramp":
        ramp[:ZPD_index * 2] = np.linspace(0, 1, ZPD_index * 2)
    else:
        rampx = np.linspace(-1, 1, ZPD_index * 2)
        ramp[:ZPD_index * 2] = 0.5 + 1.25 * rampx ** 3 - 0.75 * rampx ** 5

    if len(interferogram_map.shape) > 1:
        return interferogram_map * ramp[:, np.newaxis]
    else:
        return interferogram_map * ramp

def rotate_interferogram(pos, interferogram, zero_filling_factor):
    if len(interferogram.shape) > 1:
        Total_Interferogram = np.sum(interferogram, axis=1)
    else:
        Total_Interferogram = interferogram
    maximum = get_ZPD_pos(Total_Interferogram)
    ZF_len = sfft.next_fast_len(zero_filling_factor * pos.size, real=True)

    if len(interferogram.shape) > 1:
        Rotated_Interferogram = np.zeros([ZF_len, interferogram.shape[1]])
        Rotated_Interferogram[:interferogram.shape[0], :] = interferogram
    else:
        Rotated_Interferogram = np.zeros(ZF_len)
        Rotated_Interferogram[:interferogram.size] = interferogram
    Rotated_Interferogram = np.roll(Rotated_Interferogram, -maximum, axis=0)
    return Rotated_Interferogram

def get_phase_correction_angles(PosAxis, interferogram_map, reduction=1, zero_filling=8):
    total_Interferogram = np.sum(interferogram_map, axis=1)
    ZPD_index = get_ZPD_pos(total_Interferogram)
    Phase_PosAxis = (PosAxis - PosAxis[ZPD_index])[:2 * ZPD_index]
    Phase_Interferogram = total_Interferogram[:2 * ZPD_index]
    Phase_Interferogram = apodization_correction(Phase_PosAxis, Phase_Interferogram[:, np.newaxis],
                                                  method="Triangular", width=Phase_PosAxis[-1] / reduction)[0][:, 0]
    fft_data = rotate_interferogram(PosAxis, Phase_Interferogram, zero_filling)
    Phase_Spectrum = sfft.rfft(fft_data)
    return np.angle(Phase_Spectrum)

def find_number(text, c):
    return re.findall(r'%s(\d+)' % c, text)

def find_float(text, c):
    return re.findall(r"%s(?:\d*\.*\d+)" % c, text)

def time_to_element(time, timeresolution):
    return time / timeresolution

def findNearest(array, value):
    array = np.asarray(array)
    return (np.abs(array - value)).argmin()

def findNearestSorted(array, value):
    idx = np.searchsorted(array, value)
    if array[idx] - value > np.diff(array).mean() * 0.5:
        idx -= 1
    return idx

def findNearestSortedvalues(array, values):
    idx = np.searchsorted(array, values)
    idx[array[idx] - values > np.diff(array).mean() * 0.5] -= 1
    return idx

def monoexpdecay(t, init_t, y0, A1, tau1):
    return y0 + A1 * np.exp(-(t - init_t) / tau1)

def biexpdecay(t, init_t, y0, A1, A2, tau1, tau2, Deltatau):
    return y0 + A1 * np.exp(-(t - init_t) / tau1) + A2 * np.exp(-(t - init_t) / tau2)

def get_calibrated_spectrum_map(pos, interferogram_map, zero_filling=4, phase_corr_angle=None):
    hc = c.h * c.c / c.e * 1e9

    df = pd.read_csv('NIREOS_CAL/202301003_parameters_cal.txt', sep='\t', index_col=0, header=None, dtype='float64').T
    df.columns = ["WL", "PF"]
    df["E"] = hc / df["WL"]
    df = df.groupby("PF", as_index=False).mean()

    f = spi.InterpolatedUnivariateSpline(df["PF"], df["E"], k=2)
    inverse_f_prime = spi.UnivariateSpline(df["E"], df["PF"], k=5, s=0.4).derivative()

    nfast = sfft.next_fast_len(zero_filling * pos.size, real=True)
    pseudo_freq = sfft.rfftfreq(nfast, d=(max(pos) - min(pos)) / len(pos))

    interferogram_map = asymmetric_interferogram_correction(interferogram_map)
    Rotated_map = rotate_interferogram(pos, interferogram_map, zero_filling)
    fft_map = sfft.rfft(Rotated_map, n=nfast, norm="ortho", axis=0)
    if phase_corr_angle is not None:
        fft_map *= np.exp(-phase_corr_angle * 1j)[:, np.newaxis]

    map_spectrum = np.real(fft_map)
    energy = f(pseudo_freq[pseudo_freq > np.min(df["PF"])])

    map_spectrum = map_spectrum[pseudo_freq > np.min(df["PF"]), :]

    TotalSpectrum = np.sum(map_spectrum, axis=1)
    TotalSpectrumCorr = TotalSpectrum * inverse_f_prime(energy)

    map_spectrum *= inverse_f_prime(energy)[:, np.newaxis]

    wavelength = hc / energy
    map_spectrum_wave = np.copy(map_spectrum)
    map_spectrum_wave *= (hc / np.square(wavelength))[:, np.newaxis]

    return energy, map_spectrum, wavelength, map_spectrum_wave

def dispersion_calibration_E(energy, spectrum_map_ET, fiber: Literal["5+", "5-", "15+", "15-"] = "5+", base=4):
    debug = False
    if fiber == "15+":
        L = 17.19
    elif fiber == "15-":
        L = 15.0
    elif fiber == "5+":
        L = 7.04
    elif fiber == "5-":
        L = 5.0
    else:
        raise ValueError("Not a valid fiber value")

    hc = c.h * c.c / c.e * 1e9
    reciprocal_h = 241.8  # THz/eV = 1/(eV ps)
    E_to_omega = (2 * np.pi * reciprocal_h)
    df = pd.read_csv("Dispersion_CAL/SM2000GVD.csv", delimiter=';', decimal=',', header=1)
    df["E"] = hc / df["Wavelength"]
    df["omega"] = E_to_omega * df["E"]
    Ecenter = 0.61992  # [eV]
    interp_literature = spi.UnivariateSpline(df["omega"][::-1], df["GVD(fs2/mm)"][::-1], k=5, s=0, ext='const')
    integrated_literature = interp_literature.antiderivative()
    delta_time_sm2000 = integrated_literature(energy * E_to_omega) * L / 1000.0
    dtindex = findNearest(df["E"], Ecenter)
    times_ps = (delta_time_sm2000 - delta_time_sm2000[int(dtindex)])

    if debug:
        plt.figure()
        plt.plot(energy, times_ps, label="fitted correction curve")
        plt.plot(energy, round_to_ps(times_ps, base), label="rediscretized correction")
        plt.xlabel(r"Energy (eV)")
        plt.ylabel(r"$\Delta \tau$ (ps)")
        shifts = round_to_ps(times_ps, base).astype(int) // base
        plt.figure()
        plt.plot(energy, shifts)
        print(spectrum_map_ET.shape)

    return correct_fibre_time_dispersion(spectrum_map_ET, times_ps, base=base)

def indep_roll(arr, shifts, axis=1):
    """Apply an independent roll for each slice along the specified axis."""
    private_shifts = shifts.copy()
    arr = np.swapaxes(arr, axis, -1)
    all_idcs = np.ogrid[tuple(slice(0, n) for n in arr.shape)]
    
    # Convert negative shifts to positive values relative to the axis size
    private_shifts[private_shifts < 0] += arr.shape[-1]
    
    # Adjust the last index array by subtracting the shifts
    all_idcs = list(np.ogrid[tuple(slice(0, n) for n in arr.shape)])
    
    result = arr[tuple(all_idcs)]
    arr = np.swapaxes(result, -1, axis)
    return arr

def SM2000_dispersion(Energy, gvd=-83, L=14, center=0.61992):
    reciprocal_h = 241.8  # THz/eV = 1/(eV ps)
    omega = 2 * np.pi * reciprocal_h * (Energy - center)
    return gvd * (L / 1000) * omega  # picoseconds

def round_to_ps(times, base=4):
    return base * np.round(times / base)

def correct_fibre_time_dispersion(map, times, base=4):
    rounded_times = round_to_ps(times, base)
    shifts = rounded_times.astype(int) // base
    return indep_roll(map, -shifts, axis=1)

MAKEFILE_STEPS = 7   # number of progress steps reported by makefile()

def makefile(workdir, apodization_method, zeroFilling, fiberLength, delete_txt=False, progress=None):
    """Convert the POS/TIME/MAP files in workdir; returns the path of the .h5 file.

    progress, if given, is called as progress(step, total_steps, description).
    """
    import os

    def report(step, text):
        if progress is not None:
            progress(step, MAKEFILE_STEPS, text)

    # Get the specific file names used for the conversion.
    pos_files = glob.glob(os.path.join(workdir, '*POS.txt'))
    time_files = glob.glob(os.path.join(workdir, '*TIME.txt'))
    map_files = glob.glob(os.path.join(workdir, '*MAP.txt'))
    
    # Check that the required files exist.
    if not (pos_files and time_files and map_files):
        raise ValueError("One or more required TXT files (POS, TIME, MAP) are missing in the directory.")
    
    # Use the first matching file from each type.
    pos_file = pos_files[0]
    time_file = time_files[0]
    map_file = map_files[0]
    
    # Load the data.
    report(0, "Loading data")
    pos = np.loadtxt(pos_file)
    time = np.loadtxt(time_file)
    interferogram_map = np.loadtxt(map_file)
    
    zero_filling_factor = zeroFilling
    report(1, "Background correction")
    interferogram_map, time = cleaning_zeros(interferogram_map, time)
    interferogram_map = bg_correction(interferogram_map)
    
    report(2, "Phase correction and apodisation")
    Phase_Correction_angle = get_phase_correction_angles(pos, interferogram_map, zero_filling=zero_filling_factor, reduction=1)
    interferogram_map, apodisation_func = apodization_correction(pos, interferogram_map, method=apodization_method)
    
    report(3, "Calibrating the spectrum")
    energy, spectrum_map_ET, wave, spectrum_map_WT = get_calibrated_spectrum_map(pos, interferogram_map,
                                                                                   zero_filling=zero_filling_factor,
                                                                                   phase_corr_angle=Phase_Correction_angle)
    report(4, "Fiber dispersion correction")
    spectrum_map_ET = dispersion_calibration_E(energy, spectrum_map_ET, fiber=fiberLength)
    
    # Define the filename for the new HDF5 file based on one of the input filenames.
    filename = f"{map_file[:-3]}h5"
    
    report(5, "Saving the .h5 file")
    with h5.File(filename, 'w') as f:
        f.create_dataset("TIME", data=time.astype(np.float32))
        f.create_dataset("ENERGY", data=energy.astype(np.float32))
        f.create_dataset("SPECTRUM_MAP", data=spectrum_map_ET.astype(np.float32))
        f.create_dataset("INTERFEROGRAM_MAP", data=interferogram_map.astype(np.float32))
        f.create_dataset("POS", data=pos.astype(np.float32))
    
    # --------------------------------------------------------------------
    # New plotting code with style modifications:
    
    # 1. For the time-averaged spectrum (top subplot):
    report(6, "Drawing the preview image")
    energy_mask = (energy >= 0.5) & (energy <= 0.95)
    energy_plot = energy[energy_mask]
    avg_spectrum = np.mean(spectrum_map_ET, axis=1)
    avg_spectrum_plot = avg_spectrum[energy_mask]
    
    # 2. For the 2D colormap (bottom subplot):
    time_mask = (time >= 0) & (time <= 10000)
    time_plot = time[time_mask]
    energy_plot_2d = energy[energy_mask]
    map_plot = spectrum_map_ET[energy_mask, :][:, time_mask]
    map_plot = np.maximum(map_plot, 0)
    
    # Publication style: two square panels stacked (3.5 x 3.5 in each),
    # colourblind-friendly colours (Okabe-Ito blue line, viridis map), all borders drawn.
    with mpl.rc_context(PUBLICATION_STYLE):
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=PREVIEW_FIGSIZE, layout="constrained")

        # Top panel: time-averaged spectrum.
        ax1.plot(energy_plot, avg_spectrum_plot, color=OKABE_ITO_BLUE)
        ax1.set_xlabel('Energy (eV)')
        ax1.set_ylabel('Time-averaged intensity (a.u.)')
        ax1.set_xlim(0.5, 0.95)

        # Bottom panel: spectrum map vs time and energy.
        c = ax2.pcolormesh(time_plot, energy_plot_2d, map_plot, shading='auto', cmap='viridis')
        ax2.set_xlabel('Time (ps)')
        ax2.set_ylabel('Energy (eV)')
        ax2.set_ylim(0.5, 0.95)
        # colour bar attached to the right of the map, so both panels keep the same width
        cbar = fig.colorbar(c, cax=ax2.inset_axes([1.04, 0.0, 0.05, 1.0]), label='Intensity (a.u.)')
        cbar.outline.set_linewidth(PUBLICATION_STYLE['axes.linewidth'])

        for ax in (ax1, ax2):
            ax.set_box_aspect(1)                     # square plotting area
            for spine in ax.spines.values():         # draw all four borders
                spine.set_visible(True)

        # Save the figure as a JPEG file (with the same base name as the HDF5 file).
        jpeg_filename = os.path.splitext(filename)[0] + '.jpeg'
        fig.savefig(jpeg_filename, format='jpeg', dpi=300)
        plt.close(fig)
    
    # If deletion is requested, remove only the TXT files that were used.
    if delete_txt:
        for f in [pos_file, time_file, map_file]:
            try:
                os.remove(f)
                print(f"Deleted {f}")
            except Exception as e:
                print(f"Error deleting {f}: {e}")

    report(MAKEFILE_STEPS, "Done")
    return filename

