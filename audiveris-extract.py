import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
import numpy as np

STEP_TO_PC = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}

def load_musicxml_root(filepath: str) -> ET.Element:
    """Laster XML-roten fra enten .mxl (komprimert) eller .xml."""
    path = Path(filepath)
    if path.suffix.lower() == '.mxl':
        with zipfile.ZipFile(path, 'r') as zf:
            # Finn hovedfilen via META-INF/container.xml, eller ta første .xml
            xml_files = [f for f in zf.namelist() if f.endswith('.xml') and not f.startswith('META-INF')]
            with zf.open(xml_files[0]) as f:
                return ET.fromstring(f.read())
    return ET.parse(path).getroot()

def extract_measure_features(filepath: str, weight_by_duration: bool = True):
    """
    Returnerer en liste med dicts per takt:
    - measure: taktnummer
    - pitch_classes: sortert mengde av aktive toneklasser (0-11)
    - chroma: 12-dimensjonal normalisert vektor
    - icv: 6-dimensjonal intervallklasse-vektor (transponeringsinvariant)
    - ties_in: antall toner som klinger over fra forrige takt (bordun-indikator)
    """
    root = load_musicxml_root(filepath)
    measures_data = {}

    for part in root.findall('.//part'):
        for measure in part.findall('measure'):
            m_num = measure.get('number', '0')
            if m_num not in measures_data:
                measures_data[m_num] = {'chroma': np.zeros(12), 'ties_in': 0}

            for note in measure.findall('note'):
                # Hopp over pauser og rene forslagsnoter uten varighet
                if note.find('rest') is not None:
                    continue
                pitch = note.find('pitch')
                if pitch is None:
                    continue

                step = pitch.findtext('step')
                alter = int(float(pitch.findtext('alter', default='0')))
                pc = (STEP_TO_PC[step] + alter) % 12

                # Vekting: bruk varighet hvis tilgjengelig, ellers ren telling (1.0)
                dur_text = note.findtext('duration')
                weight = float(dur_text) if (weight_by_duration and dur_text) else 1.0
                
                measures_data[m_num]['chroma'][pc] += weight

                # Sjekk om tonen er bundet over fra forrige takt (orgelpunkt/bordun)
                for tie in note.findall('tie'):
                    if tie.get('type') == 'stop':
                        measures_data[m_num]['ties_in'] += 1

    results = []
    for m_num, data in measures_data.items():
        chroma = data['chroma']
        total = chroma.sum()
        if total > 0:
            chroma = chroma / total  # Normaliser til sannsynlighetsfordeling

        pcs = sorted(np.where(chroma > 0)[0].tolist())
        
        # Bygg 6-dimensjonal Intervallklasse-vektor (ICV: halvtoner 1 til 6)
        # Helt uavhengig av toneart og nøkkel-feil i OMR!
        icv = np.zeros(6)
        for i in range(len(pcs)):
            for j in range(i + 1, len(pcs)):
                diff = abs(pcs[i] - pcs[j])
                ic = min(diff, 12 - diff)  # Fold til intervallklasse 1..6
                if 1 <= ic <= 6:
                    # Vekt med produktet av toneklassenes vekt i takten
                    icv[ic - 1] += chroma[pcs[i]] * chroma[pcs[j]]

        if icv.sum() > 0:
            icv = icv / icv.sum()

        results.append({
            'measure': m_num,
            'pitch_classes': pcs,
            'chroma': np.round(chroma, 3),
            'icv': np.round(icv, 3),
            'ties_in': data['ties_in']
        })

    return results

# Eksempel på bruk:
if __name__ == '__main__':
    features = extract_measure_features('grieg_slatter_op72.mxl')
    for row in features[:5]:
        print(f"Takt {row['measure']:>3} | PCs: {str(row['pitch_classes']):<20} | "
              f"ICV (kvint=idx4, sek=idx1): {row['icv']} | Ties: {row['ties_in']}")
