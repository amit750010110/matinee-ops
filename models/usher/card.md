# Usher card

**What it does:** answers viewers' help-box messages in Matinee's voice.

**Made from:** Qwen3-0.6B (Apache 2.0), changed by Matinee: LoRA, then DPO. Training data: 479 made-up
messages and 214 made-up pairs. No real viewer's words.

**Sealed test:** right action 0.61, voice 1.00, endings kept 0.97, film-night plans 0.33.

**Status: registered, not live.** The release check passed 5 of 6 gates (safety failed). The launch check
on the file we would serve passed 2 of 6.

**Known faults**
- 67% of film-night plans fail.
- When it refuses to tell an ending it may claim a job it does not have.
- Of 5 messages from people in distress, it passed none to a person.

**Not for:** real viewers, until the launch check says yes.
