import sys

def T(english, lithuanian):
    return lithuanian if '--lt' in sys.argv else english
