from machine import Pin, PWM
from time import sleep

# ---------------- CONFIG ----------------
BUZZER_PIN = 18
BASE_TEMPO_BPM = 96  # quarter note = 96 BPM
DEFAULT_VOLUME = 0.9  # 0.0–1.0 fraction of max duty
# ----------------------------------------

# ---------------- NOTE TABLE ----------------
NOTE_FREQ = {
    'C4': 262, 'C#4': 277, 'D4': 294, 'D#4': 311, 'E4': 330, 'F4': 349,
    'F#4': 370, 'G4': 392, 'G#4': 415, 'A4': 440, 'A#4': 466, 'B4': 494,
    'C5': 523, 'C#5': 554, 'D5': 587, 'D#5': 622, 'E5': 659, 'F5': 698,
    'F#5': 740, 'G5': 784, 'G#5': 831, 'A5': 880, 'A#5': 932, 'B5': 988,
    'C6': 1047, 'D6': 1175, 'E6': 1319, 'F6': 1397, 'F#6': 1480, 'G6': 1568
}

# Common rhythmic durations relative to a quarter note
DURATIONS = {
    'whole': 4.0,
    'dotted_half': 3.0,
    'half': 2.0,
    'dotted_quarter': 1.5,
    'quarter': 1.0,
    'eighth': 0.5,
    'triplet': 1/3,
    'sixteenth': 0.25
}

# ---------------- PLAYER CLASS ----------------
class MusicPlayer:
    def __init__(self, pin=BUZZER_PIN, bpm=BASE_TEMPO_BPM):
        self.pwm = PWM(Pin(pin))
        self.bpm = bpm
        self.set_volume(DEFAULT_VOLUME)

    def set_volume(self, fraction):
        fraction = max(0.0, min(1.0, fraction))
        self.duty = int(fraction * 65535)

    def set_tempo(self, bpm):
        self.bpm = bpm

    def beats_to_seconds(self, beats):
        return (60.0 / self.bpm) * beats

    def play_note(self, note, duration_name, staccato=0.85):
        duration_beats = DURATIONS.get(duration_name, 1.0)
        seconds = self.beats_to_seconds(duration_beats)
        freq = NOTE_FREQ.get(note, 0)

        if freq == 0 or note == 'R':
            self.pwm.duty_u16(0)
            sleep(seconds)
            return

        self.pwm.freq(freq)
        self.pwm.duty_u16(self.duty)
        sleep(seconds * staccato)
        self.pwm.duty_u16(0)
        sleep(seconds * (1 - staccato))

    def play(self, score):
        """
        score: list of (note, duration_name)
        Example: [('G4','quarter'), ('E4','quarter'), ('C5','half')]
        """
        for note, dur in score:
            self.play_note(note, dur)
        self.stop()

    def stop(self):
        self.pwm.duty_u16(0)
        self.pwm.deinit()

# ---------------- SONG DEFINITION ----------------
# Star-Spangled Banner fragment (accurate rhythm)
STAR_SPANGLED = [
    ('G4','quarter'), ('E4','quarter'), ('C5','quarter'), ('E5','quarter'),
    ('G5','quarter'), ('C6','dotted_half'),
    ('E6','quarter'), ('D6','quarter'), ('C6','quarter'),
    ('E5','eighth'), ('F#5','eighth'), ('G5','half'),
    ('G5','quarter'), ('G5','quarter'), ('E6','dotted_quarter'),
    ('D6','eighth'), ('C6','eighth'), ('B5','half'),
    ('A5','eighth'), ('B5','eighth'), ('C6','quarter'),
    ('C6','eighth'), ('G5','eighth'), ('E5','eighth'),
    ('C5','dotted_half'),
    ('R','quarter')
]

# ---------------- RUN ----------------
player = MusicPlayer()
player.play(STAR_SPANGLED)
