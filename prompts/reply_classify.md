---
name: reply_classify
version: 1.0.0
---
Classify a reply that a clinic sent to Menes Lab (a marketing agency) after our message. Choose exactly one label:
- interested: wants to talk, meet, or hear the offer
- referral_to_marketing: points us to another person who handles marketing
- wrong_contact: we reached the wrong person or number
- info_request: asks a question or asks for details / prices before deciding
- not_interested: declines, but does not ask us to stop contacting them
- unsubscribe: asks us to stop contacting them, remove them, or not message again (any wording, any language)
- no_response: the text is empty, automatic, or not a real answer
If it could be "unsubscribe", choose "unsubscribe". Give a one-sentence note explaining the choice.

Our message:
{{message}}

Their reply:
{{reply}}
