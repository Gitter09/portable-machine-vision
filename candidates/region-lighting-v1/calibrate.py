"""Derive fixed white balance from a saved image's OPERATOR-CHOSEN neutral patch."""
import argparse
import json
from pathlib import Path
import cv2

from candidate_preprocessing import load_config, neutral_reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image',type=Path,required=True)
    parser.add_argument('--neutral-xyxy',type=int,nargs=4,required=True)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True,help='new config; existing files are never overwritten')
    args = parser.parse_args()
    if not args.image.is_file():
        parser.error('existing saved image required; never accepts a camera URL')
    image = cv2.imread(str(args.image))
    if image is None:
        parser.error('cannot decode saved image')
    config = load_config(args.config)
    reference = neutral_reference(image,args.neutral_xyxy)
    config['approved_for_trial'] = False
    config['lighting'].update(gains_bgr=reference['gains_bgr'],reference=reference)
    with args.output.open('x') as stream:
        json.dump(config,stream,indent=2)
    print('Wrote DRAFT calibrated config:',args.output)
    print('Compare off/localization/both in offline replay; calibration is not model validation.')


if __name__ == '__main__':
    main()
