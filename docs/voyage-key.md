# Get a Voyage key

Lazy Apply needs a key from [Voyage AI](https://www.voyageai.com). Voyage finds the stories that
match what a posting asks for, even when the words differ. You set it up once.

## 1. Sign up or log in

Go to [dashboard.voyageai.com](https://dashboard.voyageai.com). New there? Press **Sign up**, or
continue with Google.

<img src="images/voyage-1.png" width="720" alt="Voyage's login page, with a Sign up link and a Continue with Google button">

## 2. Create a key

Open **API keys** in the menu on the left and press **Create new secret key**.

<img src="images/voyage-2.png" width="720" alt="The API keys page, with the button Create new secret key">

Give it any name, choose **default project**, and press **Create secret key**.

<img src="images/voyage-3.png" width="520" alt="The form for a new key: a name, a project, and the button Create secret key">

## 3. Copy it into `.env`

Press **Copy**. Voyage shows the key only this once; if you lose it, make a new one.

<img src="images/voyage-4.png" width="520" alt="The new key, covered here, with a Copy button beside it">

Open `~/LazyApply/.env` in a text editor and paste the key after `VOYAGE_API_KEY=`, with no
space. On a Mac, `open -e ~/LazyApply/.env` opens it.

<img src="images/voyage-5.png" width="720" alt="The .env file with a made-up key after VOYAGE_API_KEY=">

Treat the key like a password: never put it in a posting, a story or a screenshot.

## 4. Start Lazy Apply again

Quit with `q` and run `lazyapply tui`. The Settings tab now shows ✓.

## What it costs, and what happens to your text

Read on Voyage's own pages on 2026-12-29:

- **Cost.** The first 200 million tokens of `voyage-4-lite`, the model used here, are free for every
  account. After that it is $0.02 per million ([pricing](https://docs.voyageai.com/docs/pricing)).
- **Limits.** The published request limits start once you add a payment method. The free tokens still
  apply then ([rate limits](https://docs.voyageai.com/docs/rate-limits)).
- **Your text.** Voyage is sent your stories and the requirements of each posting. It may store them
  and train on them unless you opt out, which needs a payment method and an organization admin. You
  cannot opt back in from the dashboard ([FAQ](https://docs.voyageai.com/docs/faq),
  [the switch](https://dashboard.voyageai.com/organization/tos)).
