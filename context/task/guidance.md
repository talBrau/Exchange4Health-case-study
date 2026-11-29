Resonance · Take-home case study · Setup and guidance
Case Study: Exchange4Health
Take-home setup and guidance
This guide goes with the case study and the synthetic data pack. It covers how to set up, what to send us
and what we look for on the day.
Time. We know how busy the end of term is, so please spend no more than 2 to 4 hours on this. We're not
judging whether you finish. We're looking at the quality of your thinking: how you frame the problem, the
choices you make and how you get there.
1 Setup
• Your API key. We've emailed you a personal Claude API key with $40 of credit. It's for this exercise
only, so please don't share it or put it in your code repository; keep it in an environment variable. It
stops working on 21 December.
• Claude Code. Install it from docs.claude.com and sign in with your key. If you already use Claude
Code with your own account, that's fine too.
• Models. Use Sonnet 5.5 for most of the work to make your credit go further, and switch to Opus 5.5
for harder planning or design steps if you want to. You can change model in Claude Code with
/model. If your app calls Claude once per claim, Haiku 5.5 is much cheaper for that; running
thousands of claims through a large model will use up your credit quickly.
• Running out. If you run low on credit, tell us rather than paying for more yourself.
• Other tools. Use whatever else helps: other AI tools, libraries, diagrams on paper. Just tell us what
you used.
• Data. Use only the synthetic data pack. Please don't use any real personal or health data.
2 What to send us
By 6pm UK the evening before your assessment day, reply to our email with:
• A link to your code (a GitHub repository, or a zip if you'd rather keep it private)
• A short README: what it does, how to run it, and the assumptions you made
• Your design sketch: a photo or a diagram is fine
• Optional: your Claude Code session history or CLAUDE.md, if you'd like to show how you worked
with it
Bring a laptop on the day with your app running, so you can demo it. If that's a problem, tell us and we'll
lend you one.
3 On the day
You'll have about 10 minutes to present, then we'll discuss it together. No slides needed; showing us the
app and your design is enough. Please cover:
1. How you approached the problem. Which part of claims you tackled, why, and what you left out.
2. How you designed the system. The main parts, what the AI does versus what's rules-based, and
the trade-offs you made.
3. What you built. A live demo, and what you'd do next with more time.
4. How you worked with AI. How you used Claude Code, where it helped, where it went wrong, and
how you checked its work.
4 What we look for
• Judgement. A clear reason for your choices, and a scope that fits the time.
• System thinking. A design that makes sense, with sensible guardrails and a human in the loop
where the stakes are high.
Resonance · Take-home case study · Setup and guidance
• Building with AI. You drive the AI rather than accept whatever it gives you, and you understand the
code you ship.
• Testing. Some way of showing whether it works.
• Communication. You can explain it clearly to someone who hasn't seen it.
If you lean towards engineering, we'll look more at how your system is designed. If you lean towards
transformation, we'll look more at how you approach the problem and the key next steps for implementing it
in a business, which we'll discuss live.
5 FAQs
Do I need to be a strong coder? Not necessarily. Claude Code can help you write the core of your
application, and given the time frame we're certainly not expecting you to code it by hand. We care more
about how you approach the problem and the decisions you make.
Can I use other AI tools? Yes. Tell us what you used and why.
What language should I use? Whatever you're comfortable with. Python is fine.
What if I can't finish? Show what you have and tell us what you'd do next. A clear plan and a partial build
beat a rushed full one.
Questions? Reply to our email and we'll get back to you quickly.