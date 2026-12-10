"""Labelled popup texts used as the vector index for classification."""

LABELLED_POPUPS: list[tuple[str, str]] = [
    # cookie consent
    ("We use cookies to improve your experience. Accept all cookies or manage preferences.", "cookie_consent"),
    ("This website uses cookies for analytics and personalised ads. Accept Reject Settings", "cookie_consent"),
    ("We and our partners store and access information on your device. Agree / Manage options", "cookie_consent"),
    ("Your privacy choices: we use essential and optional cookies. Allow all / Necessary only", "cookie_consent"),
    ("By clicking Accept you agree to the storing of cookies on your device to enhance site navigation", "cookie_consent"),
    ("Cookie settings. Strictly necessary, performance and targeting cookies. Confirm my choices", "cookie_consent"),
    ("We value your privacy. Consent to data processing for measurement and advertising.", "cookie_consent"),
    ("GDPR notice: this site uses tracking technologies. Accept or decline.", "cookie_consent"),
    # newsletter / email capture
    ("Subscribe to our newsletter and get 10% off your first order. Enter your email.", "newsletter"),
    ("Don't miss out! Sign up for weekly updates straight to your inbox.", "newsletter"),
    ("Join 50,000 readers. Get the best stories delivered by email every morning.", "newsletter"),
    ("Get exclusive deals. Enter your email address to join our mailing list.", "newsletter"),
    ("Before you go, sign up for our free newsletter. No spam, unsubscribe any time.", "newsletter"),
    ("Stay in the loop with product news and offers. Email address. Subscribe", "newsletter"),
    ("Want 15% off? Join the club with your email and we'll send you a code.", "newsletter"),
    ("Enter your email to receive our free guide and weekly tips.", "newsletter"),
    # paywall / sign-in wall
    ("You have read all your free articles this month. Subscribe to keep reading.", "paywall"),
    ("This content is for subscribers only. Start your free trial or log in.", "paywall"),
    ("Sign in to continue reading. Create a free account to unlock this article.", "paywall"),
    ("Unlock unlimited access for just 1 pound a week. Cancel anytime.", "paywall"),
    ("Register to read the rest of this story. Already a member? Log in", "paywall"),
    ("Premium article. Become a member to read the full piece.", "paywall"),
    ("Continue reading with a digital subscription. Choose your plan.", "paywall"),
    ("You've reached your limit of free stories. Support our journalism by subscribing.", "paywall"),
    # chat widget
    ("Hi there! Need help? Chat with our team, we usually reply in a few minutes.", "chat_widget"),
    ("Questions? Our support assistant is online. Start a conversation.", "chat_widget"),
    ("Hello, how can we help you today? Type your message", "chat_widget"),
    ("Talk to sales. Send us a message and we'll get back to you.", "chat_widget"),
    ("Live chat: an agent is available now. Ask us anything.", "chat_widget"),
    ("Hey! I'm the virtual assistant. What are you looking for?", "chat_widget"),
    ("Got a question? Message us and we'll reply straight away.", "chat_widget"),
    ("Need a hand with your order? Chat now", "chat_widget"),
    # advert / interstitial / promo
    ("Advertisement. Continue to site in 5 seconds. Skip ad", "advert"),
    ("Flash sale! 50% off everything today only. Shop now", "advert"),
    ("Sponsored: download our app for the best experience. Get it on Google Play", "advert"),
    ("Black Friday deals are live. Up to 70% off selected items.", "advert"),
    ("Special offer just for you. Claim your free gift with any purchase.", "advert"),
    ("Ad. Close this ad to continue to your content.", "advert"),
    ("Open in app for a better experience. Install now", "advert"),
    ("Win a holiday! Enter our prize draw today. Terms apply.", "advert"),
]

CATEGORIES = sorted({label for _, label in LABELLED_POPUPS})
