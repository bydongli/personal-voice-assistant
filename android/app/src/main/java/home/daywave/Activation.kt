package home.daywave

fun matchesWake(words: String, phrase: String): Boolean =
    phrase.isNotBlank() && " $words ".contains(" $phrase ")
