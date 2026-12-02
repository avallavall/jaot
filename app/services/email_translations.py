"""
Translation dictionaries for the emails the platform sends.

Structure: EMAIL_TRANSLATIONS[email_key][string_key][locale] = translated_text

The emails cover the five languages the product ships (en, es, ca, fr, de); the
footer also carries twelve more. get_email_string() falls back to English.
"""

EMAIL_TRANSLATIONS: dict[str, dict[str, dict[str, str]]] = {
    # ---------------------------------------------------------------------
    # Transactional auth emails. They are sent the moment someone acts, so they
    # follow User.locale — which is set from the language they signed up in.
    # ---------------------------------------------------------------------
    "verify_email": {
        "subject": {
            "en": "Verify your JAOT email",
            "es": "Verifica tu correo de JAOT",
            "ca": "Verifica el teu correu de JAOT",
            "fr": "Vérifiez votre adresse e-mail JAOT",
            "de": "Bestätigen Sie Ihre JAOT-E-Mail-Adresse",
        },
        "heading": {
            "en": "Welcome to JAOT!",
            "es": "¡Te damos la bienvenida a JAOT!",
            "ca": "Et donem la benvinguda a JAOT!",
            "fr": "Bienvenue sur JAOT !",
            "de": "Willkommen bei JAOT!",
        },
        "body": {
            "en": "Please verify your email by clicking the link below:",
            "es": "Verifica tu correo haciendo clic en el enlace de abajo:",
            "ca": "Verifica el teu correu fent clic a l’enllaç de sota:",
            "fr": "Veuillez vérifier votre adresse e-mail en cliquant sur le lien ci-dessous :",
            "de": "Bitte bestätigen Sie Ihre E-Mail-Adresse über den folgenden Link:",
        },
        "cta": {
            "en": "Verify Email",
            "es": "Verificar correo",
            "ca": "Verificar correu",
            "fr": "Vérifier l’adresse e-mail",
            "de": "E-Mail bestätigen",
        },
        "expiry": {
            "en": "This link expires in 24 hours.",
            "es": "Este enlace caduca en 24 horas.",
            "ca": "Aquest enllaç caduca en 24 hores.",
            "fr": "Ce lien expire dans 24 heures.",
            "de": "Dieser Link läuft in 24 Stunden ab.",
        },
    },
    "workspace_invite": {
        "subject": {
            "en": "You have been invited to a workspace on JAOT",
            "es": "Te han invitado a un espacio de trabajo en JAOT",
            "ca": "T'han convidat a un espai de treball a JAOT",
            "fr": "Vous êtes invité à un espace de travail sur JAOT",
            "de": "Sie wurden zu einem Arbeitsbereich auf JAOT eingeladen",
        },
        "heading": {
            "en": "Join your team",
            "es": "Únete a tu equipo",
            "ca": "Uneix-te al teu equip",
            "fr": "Rejoignez votre équipe",
            "de": "Treten Sie Ihrem Team bei",
        },
        "body": {
            "en": "You have been invited to the workspace {workspace}. Sign in with this email address and accept the invite:",
            "es": "Te han invitado al espacio de trabajo {workspace}. Inicia sesión con esta dirección de correo y acepta la invitación:",
            "ca": "T'han convidat a l'espai de treball {workspace}. Inicia la sessió amb aquesta adreça de correu i accepta la invitació:",
            "fr": "Vous êtes invité à l'espace de travail {workspace}. Connectez-vous avec cette adresse e-mail et acceptez l'invitation :",
            "de": "Sie wurden in den Arbeitsbereich {workspace} eingeladen. Melden Sie sich mit dieser E-Mail-Adresse an und nehmen Sie die Einladung an:",
        },
        "cta": {
            "en": "Accept the invite",
            "es": "Aceptar la invitación",
            "ca": "Acceptar la invitació",
            "fr": "Accepter l'invitation",
            "de": "Einladung annehmen",
        },
        "expiry": {
            "en": "This invite expires in 7 days.",
            "es": "Esta invitación caduca en 7 días.",
            "ca": "Aquesta invitació caduca en 7 dies.",
            "fr": "Cette invitation expire dans 7 jours.",
            "de": "Diese Einladung läuft in 7 Tagen ab.",
        },
        "ignore": {
            "en": "If you were not expecting this, you can ignore this email.",
            "es": "Si no esperabas esta invitación, puedes ignorar este mensaje.",
            "ca": "Si no esperaves aquesta invitació, pots ignorar aquest missatge.",
            "fr": "Si vous ne vous attendiez pas à cette invitation, ignorez cet e-mail.",
            "de": "Wenn Sie diese Einladung nicht erwartet haben, ignorieren Sie diese E-Mail.",
        },
    },
    "reset_password": {
        "subject": {
            "en": "Reset your JAOT password",
            "es": "Restablece tu contraseña de JAOT",
            "ca": "Restableix la teva contrasenya de JAOT",
            "fr": "Réinitialisez votre mot de passe JAOT",
            "de": "Setzen Sie Ihr JAOT-Passwort zurück",
        },
        "heading": {
            "en": "Password Reset",
            "es": "Restablecer contraseña",
            "ca": "Restablir contrasenya",
            "fr": "Réinitialisation du mot de passe",
            "de": "Passwort zurücksetzen",
        },
        "body": {
            "en": "Click the link below to reset your password:",
            "es": "Haz clic en el enlace de abajo para restablecer tu contraseña:",
            "ca": "Fes clic a l’enllaç de sota per restablir la teva contrasenya:",
            "fr": "Cliquez sur le lien ci-dessous pour réinitialiser votre mot de passe :",
            "de": "Klicken Sie auf den folgenden Link, um Ihr Passwort zurückzusetzen:",
        },
        "cta": {
            "en": "Reset Password",
            "es": "Restablecer contraseña",
            "ca": "Restablir contrasenya",
            "fr": "Réinitialiser le mot de passe",
            "de": "Passwort zurücksetzen",
        },
        "expiry": {
            "en": "This link expires in 1 hour.",
            "es": "Este enlace caduca en 1 hora.",
            "ca": "Aquest enllaç caduca en 1 hora.",
            "fr": "Ce lien expire dans 1 heure.",
            "de": "Dieser Link läuft in 1 Stunde ab.",
        },
        "ignore": {
            "en": "If you didn't request this, please ignore this email.",
            "es": "Si no has solicitado esto, ignora este mensaje.",
            "ca": "Si no ho has sol·licitat, ignora aquest missatge.",
            "fr": "Si vous n’êtes pas à l’origine de cette demande, ignorez cet e-mail.",
            "de": "Wenn Sie das nicht angefordert haben, ignorieren Sie diese E-Mail bitte.",
        },
    },
    "account_invite": {
        "subject": {
            "en": "Your JAOT account is ready",
            "es": "Tu cuenta de JAOT está lista",
            "ca": "El teu compte de JAOT està a punt",
            "fr": "Votre compte JAOT est prêt",
            "de": "Ihr JAOT-Konto ist bereit",
        },
        "heading": {
            "en": "Welcome to JAOT!",
            "es": "¡Te damos la bienvenida a JAOT!",
            "ca": "Et donem la benvinguda a JAOT!",
            "fr": "Bienvenue sur JAOT !",
            "de": "Willkommen bei JAOT!",
        },
        "body": {
            "en": "An administrator created a JAOT account for you with this email address. Choose a password to sign in:",
            "es": "Un administrador ha creado una cuenta de JAOT para ti con esta dirección de correo. Elige una contraseña para iniciar sesión:",
            "ca": "Un administrador ha creat un compte de JAOT per a tu amb aquesta adreça de correu. Tria una contrasenya per iniciar la sessió:",
            "fr": "Un administrateur a créé un compte JAOT pour vous avec cette adresse e-mail. Choisissez un mot de passe pour vous connecter :",
            "de": "Ein Administrator hat mit dieser E-Mail-Adresse ein JAOT-Konto für Sie angelegt. Wählen Sie ein Passwort, um sich anzumelden:",
        },
        "cta": {
            "en": "Choose a password",
            "es": "Elegir una contraseña",
            "ca": "Triar una contrasenya",
            "fr": "Choisir un mot de passe",
            "de": "Passwort wählen",
        },
        "expiry": {
            "en": "This link expires in 7 days.",
            "es": "Este enlace caduca en 7 días.",
            "ca": "Aquest enllaç caduca en 7 dies.",
            "fr": "Ce lien expire dans 7 jours.",
            "de": "Dieser Link läuft in 7 Tagen ab.",
        },
        "ignore": {
            "en": "If you were not expecting this, you can ignore this email.",
            "es": "Si no esperabas este mensaje, puedes ignorarlo.",
            "ca": "Si no esperaves aquest missatge, pots ignorar-lo.",
            "fr": "Si vous ne vous attendiez pas à ce message, ignorez-le.",
            "de": "Wenn Sie diese Nachricht nicht erwartet haben, ignorieren Sie sie.",
        },
    },
    "email_change_confirm": {
        "subject": {
            "en": "Confirm your new JAOT email address",
            "es": "Confirma tu nueva dirección de correo de JAOT",
            "ca": "Confirma la teva nova adreça de correu de JAOT",
            "fr": "Confirmez votre nouvelle adresse e-mail JAOT",
            "de": "Bestätigen Sie Ihre neue JAOT-E-Mail-Adresse",
        },
        "heading": {
            "en": "Confirm your new email address",
            "es": "Confirma tu nueva dirección de correo",
            "ca": "Confirma la teva nova adreça de correu",
            "fr": "Confirmez votre nouvelle adresse e-mail",
            "de": "Bestätigen Sie Ihre neue E-Mail-Adresse",
        },
        "body": {
            "en": "You asked to use this address for your JAOT account. Open the link below to confirm it:",
            "es": "Has pedido usar esta dirección para tu cuenta de JAOT. Abre el enlace de abajo para confirmarla:",
            "ca": "Has demanat fer servir aquesta adreça per al teu compte de JAOT. Obre l’enllaç de sota per confirmar-la:",
            "fr": "Vous avez demandé à utiliser cette adresse pour votre compte JAOT. Ouvrez le lien ci-dessous pour la confirmer :",
            "de": "Sie möchten diese Adresse für Ihr JAOT-Konto verwenden. Öffnen Sie den folgenden Link, um sie zu bestätigen:",
        },
        "cta": {
            "en": "Confirm email address",
            "es": "Confirmar dirección",
            "ca": "Confirmar l’adreça",
            "fr": "Confirmer l’adresse",
            "de": "Adresse bestätigen",
        },
        "expiry": {
            "en": "This link expires in 24 hours.",
            "es": "Este enlace caduca en 24 horas.",
            "ca": "Aquest enllaç caduca en 24 hores.",
            "fr": "Ce lien expire dans 24 heures.",
            "de": "Dieser Link läuft in 24 Stunden ab.",
        },
        "ignore": {
            "en": "If you did not ask for this, ignore this email. The account keeps its current address.",
            "es": "Si no lo has pedido tú, ignora este mensaje. La cuenta conserva su dirección actual.",
            "ca": "Si no ho has demanat tu, ignora aquest missatge. El compte conserva la seva adreça actual.",
            "fr": "Si vous n’êtes pas à l’origine de cette demande, ignorez cet e-mail. Le compte garde son adresse actuelle.",
            "de": "Wenn Sie das nicht angefordert haben, ignorieren Sie diese E-Mail. Das Konto behält seine bisherige Adresse.",
        },
    },
    "email_change_notice": {
        "subject": {
            "en": "Someone asked to change your JAOT email address",
            "es": "Alguien ha pedido cambiar tu dirección de correo de JAOT",
            "ca": "Algú ha demanat canviar la teva adreça de correu de JAOT",
            "fr": "Quelqu’un a demandé à changer votre adresse e-mail JAOT",
            "de": "Jemand möchte Ihre JAOT-E-Mail-Adresse ändern",
        },
        "heading": {
            "en": "Email change requested",
            "es": "Cambio de correo solicitado",
            "ca": "Canvi de correu sol·licitat",
            "fr": "Changement d’adresse demandé",
            "de": "Änderung der E-Mail-Adresse angefordert",
        },
        "body": {
            "en": "Someone asked to change the email address of your JAOT account to {email}.",
            "es": "Alguien ha pedido cambiar la dirección de correo de tu cuenta de JAOT a {email}.",
            "ca": "Algú ha demanat canviar l’adreça de correu del teu compte de JAOT a {email}.",
            "fr": "Quelqu’un a demandé à changer l’adresse e-mail de votre compte JAOT pour {email}.",
            "de": "Jemand möchte die E-Mail-Adresse Ihres JAOT-Kontos in {email} ändern.",
        },
        "pending": {
            "en": "The address changes only after someone opens the link we sent to the new address.",
            "es": "La dirección solo cambia cuando alguien abre el enlace que hemos enviado a la nueva dirección.",
            "ca": "L’adreça només canvia quan algú obre l’enllaç que hem enviat a la nova adreça.",
            "fr": "L’adresse ne change que lorsque quelqu’un ouvre le lien envoyé à la nouvelle adresse.",
            "de": "Die Adresse ändert sich erst, wenn jemand den Link öffnet, den wir an die neue Adresse geschickt haben.",
        },
        "warning": {
            "en": "If this was not you, change your password now. The request needed your password.",
            "es": "Si no has sido tú, cambia tu contraseña ahora. La solicitud necesitaba tu contraseña.",
            "ca": "Si no has estat tu, canvia la teva contrasenya ara. La sol·licitud necessitava la teva contrasenya.",
            "fr": "Si ce n’était pas vous, changez votre mot de passe maintenant. La demande nécessitait votre mot de passe.",
            "de": "Wenn Sie das nicht waren, ändern Sie jetzt Ihr Passwort. Für die Anfrage war Ihr Passwort nötig.",
        },
        "cta": {
            "en": "Reset your password",
            "es": "Restablecer la contraseña",
            "ca": "Restablir la contrasenya",
            "fr": "Réinitialiser le mot de passe",
            "de": "Passwort zurücksetzen",
        },
    },
    # The two notifications that can be emailed, in the words the in-app list
    # uses (frontend/messages/*.json, common.notifications.types). They were
    # sent with the English title and message stored on the row, whatever
    # language the author had chosen.
    "notification_new_review": {
        "title": {
            "en": "New review",
            "es": "Nueva reseña",
            "ca": "Ressenya nova",
            "fr": "Nouvel avis",
            "de": "Neue Bewertung",
        },
        "message": {
            "en": "Your model “{model}” got a review: {stars}",
            "es": "Tu modelo «{model}» ha recibido una reseña: {stars}",
            "ca": "El teu model «{model}» ha rebut una ressenya: {stars}",
            "fr": "Votre modèle « {model} » a reçu un avis : {stars}",
            "de": "Ihr Modell „{model}“ hat eine Bewertung erhalten: {stars}",
        },
    },
    "notification_model_activated": {
        "title": {
            "en": "Model adopted",
            "es": "Modelo adoptado",
            "ca": "Model adoptat",
            "fr": "Modèle adopté",
            "de": "Modell übernommen",
        },
        "message": {
            "en": "Your model “{model}” was added to another team's studio.",
            "es": "Tu modelo «{model}» se ha añadido al estudio de otro equipo.",
            "ca": "El teu model «{model}» s’ha afegit a l’estudi d’un altre equip.",
            "fr": "Votre modèle « {model} » a été ajouté au studio d’une autre équipe.",
            "de": "Ihr Modell „{model}“ wurde dem Studio eines anderen Teams hinzugefügt.",
        },
    },
    "footer": {
        "brand": {
            "en": "JAOT — Optimization as a Service",
            "es": "JAOT — Optimización como servicio",
            "ca": "JAOT — Optimització com a servei",
            "fr": "JAOT — Optimisation en tant que service",
            "de": "JAOT — Optimierung als Service",
            "it": "JAOT — Ottimizzazione come servizio",
            "pt": "JAOT — Otimização como serviço",
            "nl": "JAOT — Optimalisatie als service",
            "pl": "JAOT — Optymalizacja jako usługa",
            "ro": "JAOT — Optimizare ca serviciu",
            "el": "JAOT — Βελτιστοποίηση ως υπηρεσία",
            "cs": "JAOT — Optimalizace jako služba",
            "sv": "JAOT — Optimering som tjänst",
            "da": "JAOT — Optimering som tjeneste",
            "fi": "JAOT — Optimointi palveluna",
            "hu": "JAOT — Optimalizálás szolgáltatásként",
            "ru": "JAOT — Оптимизация как сервис",
        },
        "docsLink": {
            "en": "Docs",
            "es": "Documentación",
            "ca": "Documentació",
            "fr": "Documentation",
            "de": "Dokumentation",
            "it": "Documentazione",
            "pt": "Documentação",
            "nl": "Documentatie",
            "pl": "Dokumentacja",
            "ro": "Documentație",
            "el": "Τεκμηρίωση",
            "cs": "Dokumentace",
            "sv": "Dokumentation",
            "da": "Dokumentation",
            "fi": "Dokumentaatio",
            "hu": "Dokumentáció",
            "ru": "Документация",
        },
        "supportLink": {
            "en": "Support",
            "es": "Soporte",
            "ca": "Suport",
            "fr": "Support",
            "de": "Support",
            "it": "Supporto",
            "pt": "Suporte",
            "nl": "Ondersteuning",
            "pl": "Wsparcie",
            "ro": "Suport",
            "el": "Υποστήριξη",
            "cs": "Podpora",
            "sv": "Support",
            "da": "Support",
            "fi": "Tuki",
            "hu": "Támogatás",
            "ru": "Поддержка",
        },
        "unsubscribe": {
            "en": "You're receiving this because you signed up for JAOT.",
            "es": "Recibes esto porque te registraste en JAOT.",
            "ca": "Reps això perquè et vas registrar a JAOT.",
            "fr": "Vous recevez ceci parce que vous vous êtes inscrit sur JAOT.",
            "de": "Sie erhalten diese E-Mail, weil Sie sich bei JAOT registriert haben.",
            "it": "Ricevi questa email perché ti sei registrato su JAOT.",
            "pt": "Recebe isto porque se registou no JAOT.",
            "nl": "U ontvangt dit omdat u zich heeft aangemeld bij JAOT.",
            "pl": "Otrzymujesz to, ponieważ zarejestrowałeś się w JAOT.",
            "ro": "Primești acest email pentru că te-ai înregistrat la JAOT.",
            "el": "Λαμβάνετε αυτό επειδή εγγραφήκατε στο JAOT.",
            "cs": "Toto dostáváte, protože jste se zaregistrovali v JAOT.",
            "sv": "Du får detta eftersom du registrerade dig på JAOT.",
            "da": "Du modtager dette, fordi du tilmeldte dig JAOT.",
            "fi": "Saat tämän, koska rekisteröidyit JAOTan.",
            "hu": "Azért kapja ezt, mert regisztrált az Opterába.",
            "ru": "Вы получаете это письмо, так как зарегистрировались в JAOT.",
        },
        "unsubscribeLink": {
            "en": "Unsubscribe",
            "es": "Cancelar suscripción",
            "ca": "Cancel·lar subscripció",
            "fr": "Se désinscrire",
            "de": "Abmelden",
            "it": "Annulla iscrizione",
            "pt": "Cancelar subscrição",
            "nl": "Uitschrijven",
            "pl": "Wypisz się",
            "ro": "Dezabonare",
            "el": "Κατάργηση εγγραφής",
            "cs": "Odhlásit odběr",
            "sv": "Avprenumerera",
            "da": "Afmeld",
            "fi": "Peruuta tilaus",
            "hu": "Leiratkozás",
            "ru": "Отписаться",
        },
    },
}


def get_email_string(email_key: str, string_key: str, locale: str | None = None) -> str:
    """Get a translated email string with English fallback.

    Args:
        email_key: Email identifier (verify_email, reset_password, footer, ...)
        string_key: String identifier within the email
        locale: Target locale (None or unknown falls back to English)

    Returns:
        Translated string, or English fallback if locale not found.
    """
    strings = EMAIL_TRANSLATIONS.get(email_key, {}).get(string_key, {})
    if not strings:
        return ""

    if locale and locale in strings:
        return strings[locale]

    # Fallback to English
    return strings.get("en", "")
