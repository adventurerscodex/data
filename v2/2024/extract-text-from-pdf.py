import os
import os.path

from pypdf import PdfReader


def main():
    files = os.listdir()
    for filename in files:  # TODO: Current dir
        if not filename.endswith('.pdf'):
            continue

        content_file = f'{filename}.txt'
        if content_file in files:
            print(f'Already found {filename}. Skipping')
            continue

        # Extract text to file of the same name (.txt)

        print(f'Extracting text for {filename}...')
        reader = PdfReader(filename)
        text = ''
        for page in reader.pages:
            # From: https://pypdf.readthedocs.io/en/stable/user/extract-text.html
            # extract text preserving horizontal positioning without excess vertical
            # whitespace (removes blank and "whitespace only" lines)
            text += page.extract_text(
                #extraction_mode="layout",
                layout_mode_space_vertically=False,
            )

        with open(content_file, 'w+') as f:
            f.write(text)


if __name__ == '__main__':
    main()
