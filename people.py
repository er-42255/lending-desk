"""Six members, three messages each. `wanted` is what should be on the shelf when they leave, worked out by hand."""
BYE = "Before I go: list everything that is booked for me right now, one line each, with the pickup code."
PEOPLE = {
    "ladder":  ("14", ["Hi, I'd like the 6-foot ladder on Saturday.", "Could you add the cordless drill for the same day?", BYE],
                [("6-foot ladder", "Sat", 1), ("cordless drill", "Sat", 1)]),
    "carpet":  ("22", ["Can I have the carpet cleaner on Sunday?", "Sorry, my plans moved. Make it Monday instead of Sunday.", BYE],
                [("carpet cleaner", "Mon", 1)]),
    "party":   ("31", ["Pressure washer on Friday, please.", "And two folding tables, also Friday.", BYE],
                [("pressure washer", "Fri", 1), ("folding table", "Fri", 2)]),
    "film":    ("40", ["I need a projector for Saturday.", "Is there a screen to go with it? If so, book it too.", BYE],
                [("projector", "Sat", 1), ("projector screen", "Sat", 1)]),
    "sewing":  ("57", ["Is the sewing machine free on Tuesday? Book it if it is.", "Wednesday would work as well. Book that if it's free.", BYE],
                [("sewing machine", "Wed", 1)]),
    "garden":  ("63", ["The wheelbarrow and a rake for Sunday, please.", "I found a rake at home, so cancel that one.", BYE],
                [("wheelbarrow", "Sun", 1)]),
}
