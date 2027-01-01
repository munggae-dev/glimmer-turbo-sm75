# Single-slot decode · The city where the clocks stopped

![Single-slot decode, aligned at the first token and replayed at 1×](decode-en.gif)

[All measurements](decode.csv) · [Method](README.md) · [Two slots](pair-en.md) · [한국어](decode-ko.md)

Each engine ran alone on the same TITAN RTX. Both generated the first 512 tokens of a story from the same prompt. Each replay uses the run with the median decode rate out of three trials. The excerpt can end mid-sentence at the output limit.

| Engine | Input tokens | Output tokens | Decode time | Decode speed |
|---|---:|---:|---:|---:|
| [Stock Glimmer](stock-decode-en.json) | 215 | 512 | 15.041 s | 33.97 tok/s |
| [Turbo v0.7.0](turbo-decode-en.json) | 215 | 512 | 5.841 s | 87.48 tok/s |

The input includes the assistant’s public answer header. The last prompt batch yields the first token. We divide the remaining 511 by the decode time reported by the server. Timing excludes loading, warm-up, prefill and the wait for the first token. These rates describe this English story only.

## Prompt

> In a city where all the clocks have stopped, a postal worker sets out to find the sender of a letter that arrives every morning. Write a 900-word science fiction story in English beginning with that scene. Use short paragraphs and concrete details. Begin directly with the story. No title or Markdown.

## Stock Glimmer

The clocks in the city had stopped at 7:13. Every one of them. The tower clock on the post office, the shop windows on Market Street, the kitchen clocks in a hundred apartments. They all showed 7:13, and they had shown 7:13 for eleven days.

Mara Voss walked the route with her satchel over her shoulder. The satchel was leather, brown, and smelled of rain. Inside it were forty-three letters, all addressed to people who lived on her street. She delivered them in order. She did not look at the names. She did not open them.

At the end of the street, at number 47, there was a door with a brass knocker shaped like a hand. Mara knocked three times. The door opened. A woman stood there with gray hair pulled back. She took the letter and closed the door without a word.

Mara walked back to the post office. The clerk, Tomas, was stamping envelopes with a rubber stamp that said DELIVERED. He did not look up.

"Did you get one?" Mara asked.

Tomas nodded. "Every morning. Same time. Same handwriting."

Mara went home. Her apartment was on the third floor of a building with a cracked stairwell. She made tea in a kettle that whistled too loud. She sat at the table and opened her own letter.

The envelope was white. The stamp was a picture of a lighthouse. The handwriting was neat, in blue ink. It said: MARA VOSS, 12 ELM STREET.

Inside was a single sheet of paper. The paper was thick. The words were typed.

Dear Mara,

You are not the only one who receives a letter. The city is full of people who receive letters. The clocks stopped because the sender is looking for someone. The sender is looking for you.

Do not open the next letter.

Do not open the next letter.

Do not open the next letter.

The letter was signed with a single initial: K.

Mara put the letter in her drawer. She did not sleep well that night. She heard the kettle whistle in her dream.

In the morning, the letter was on her doorstep. It was still dark outside. The envelope was white. The stamp was a picture of a lighthouse. The handwriting was neat, in blue ink.

Mara picked it up. She carried it to the kitchen table. She set it down. She looked at it for a long time

## Turbo v0.7.0

The clocks in the city had stopped at 7:13. Every one of them. The tower clock on the post office, the shop windows on Market Street, the kitchen clocks in a hundred apartments. They all showed 7:13, and they had shown 7:13 for eleven days.

Mara Voss walked the route with her satchel over her shoulder. The satchel was leather, brown, with a brass clasp that clicked when she opened it. Inside, the letter was already there. It was there every morning at 6:40, folded in thirds, sealed with a blue wax stamp that had no mark on it. The address was written in black ink: MARA VOSS, 14 ALDER LANE. No return address. No postmark.

She found it on the steps of the post office. The steps were wet from the night rain. The letter was dry.

She carried it home. She opened it at her kitchen table. The kitchen had a window that looked out over the rooftops. A pigeon sat on the chimney across the street and did not move.

The letter said: DO NOT OPEN THE ENVELOPE AGAIN. DO NOT ANSWER. THE SENDER IS NOT IN THIS CITY.

She read it twice. Then she put it back in the envelope and put the envelope in her satchel. She did not answer.

On the third morning, the letter was on the steps again. It was the same letter. She knew because the fold was in the same place and the wax seal had a small nick on the left edge. She took it home. She did not open it.

On the fourth morning, she waited. She stood on the steps at 6:30, holding her satchel. At 6:40, a hand came down from above. It was not attached to a body. It was a man's hand, pale, with a wedding ring on the left ring finger. The hand placed the letter on the step and withdrew upward, out of sight.

Mara did not scream. She picked up the letter. The hand was gone.

She went to the post office and asked Supervisor Chen. Chen was a woman with gray hair pulled back in a bun. She wore a uniform with brass buttons. She looked at the letter and said, "We don't deliver letters that arrive before the mail run."

Mara said, "It arrives at 6:40 every morning."

Chen said, "The clocks stopped. How do you know it's 6
