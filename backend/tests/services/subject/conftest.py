import pytest


@pytest.fixture(scope="class")
def contents() -> list:
    # The keywords go to the `subject` attribute of the content, which
    # is what gets indexed as `Subject`. (A `subjects` key would only
    # set an attribute of that name here, and index nothing.)
    return [
        {
            "_container": "",
            "type": "Document",
            "id": "chemie",
            "title": "Topic one",
            "subject": ("Chemie",),
            "language": "en",
        },
        {
            "_container": "",
            "type": "Document",
            "id": "both",
            "title": "Topic two",
            "subject": ("Chemie", "Physik"),
            "language": "en",
        },
        {
            "_container": "",
            "type": "News Item",
            "id": "physik",
            "title": "Topic three",
            "subject": ("Physik",),
            "language": "en",
        },
        {
            "_container": "",
            "type": "Document",
            "id": "phrase",
            "title": "Topic four",
            "subject": ("Große Übersicht",),
            "language": "en",
        },
        {
            "_container": "",
            "type": "Document",
            "id": "special",
            "title": "Topic five",
            "subject": (
                "R AND D",
                'say "hi"',
                "a:b",
                "C++ & co #1",
                "back\\slash",
                "(1+1)*2?",
                "100%",
                "%26",
                "a=b/c?d",
            ),
            "language": "en",
        },
        {
            "_container": "",
            "type": "Document",
            "id": "untagged",
            "title": "Topic six",
            "language": "en",
        },
    ]
