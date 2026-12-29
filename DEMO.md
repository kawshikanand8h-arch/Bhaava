# Bhaava · Public demonstration

The submission cut is the captioned 90-second, 1920×1080 screen recording. The two reference tones are its only audio. The 30-second cut is captioned and silent. Both show real app interactions; private speech and transcripts are excluded. The captions stand on their own without a separate narration recording.

To rehearse from the repository, run `BHAAVA_OPEN_DEMO=1 python -m streamlit run app.py --server.address 127.0.0.1` without credentials or a configured archive. Start at **Demo**, reveal the pilot, preview manual controls, generate and revise a synthetic take, then open **Research Dashboard**.

## 90-second shot list and voiceover

The screen recording uses the public build, labeled tones and the measured pilot results. No beta speech is included. Use headphones and record a dry microphone track. Leave seconds 6–10 for the two tones. Each quoted line below is also a subtitle cue.

| Seconds | Screen | Voiceover |
|---|---|---|
| 0–6 | Demo | “Same words. Same voice. Can you hear the difference? These are test tones.” |
| 6–10 | Play both clips | [Two synthetic test tones] |
| 10–15 | Reveal the speech experiment | “The speech stays private. Here are the measurements from four genuine recordings.” |
| 15–20 | Show the dialogue column | “Within each language I kept the line and requested speaker fixed.” |
| 20–27 | Director Studio → speech provider | “In Bhaava, I can change the direction without changing the dialogue.” |
| 27–35 | Show previews for both takes | “Here, Happy and Angry are the only differences. I can inspect both scripts before authorizing any generation.” |
| 35–40 | Offline tones → Generate Pair | “I’ll demonstrate the editing workflow with local test tones.” |
| 40–45 | Change A to 550 Hz → Revise Take A | “I can revise just one take while keeping the original.” |
| 45–50 | Revision Comparison and restore | “Both versions remain available to compare or restore.” |
| 50–57 | Research Dashboard | “For the speech pilot, I used Sarvam's latest TTS model in English and Malayalam.” |
| 57–65 | Show both lines | “I heard a difference in delivery, and the Malayalam sounded natural to me. That’s my personal impression.” |
| 65–73 | Highlight the measured changes | “Median pitch rose by about thirty percent in English and four percent in Malayalam. RMS increased in both pairs.” |
| 73–80 | Independent listeners | “This pilot measured the signal. It did not test whether listeners recognize either emotion.” |
| 80–86 | Return to Acoustic comparison | “I’d ask the model team to repeat this comparison across more lines and speakers.” |
| 86–90 | Hold the final results | “Bhaava preserves the performance and the evidence.” |

## 30-second pitch

“Same words. Same voice. Can you hear the difference? I’m Kawshik Anand VS. I built Bhaava to direct and compare performances without rewriting the line. With Sarvam's latest TTS model, I recorded Happy and Angry takes in English and Malayalam. Angry had higher pitch and RMS in both pairs. Bhaava keeps each revision available. My next question is what independent listeners hear.”

## Optional narration for a future cut

If adding narration later, record at 48 kHz and follow the timing above. Review the resulting video for subtitle sync, Malayalam rendering, private browser chrome, credentials, request IDs, private speech and other restricted material.
