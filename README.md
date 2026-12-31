# Music Metadata Editor (MME)

A KDE-friendly audio metadata editor. I generated this with GPT for
personal use.

## Features

- Edit Artist, Album and Genre tags.
- Recursively scan audio folders.
- Normalize music folder structures to (Genre)/(Artist)/(Album)/(Song)
- Convert WAV files to Opus using FFmpeg.
- Remember previously entered metadata.


![image](mme-screenshot.png)


## Requirements

- Python 3.10+
- PySide6
- Mutagen
- FFmpeg with libopus encoder support

## Installation

Install using pipx:

    git clone https://github.com/garyg1/mme
    cd mme
    pipx install .
    # install the .desktop file
    mme --install

