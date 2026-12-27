import unittest

import filename_capitalize


class FilenameCapitalizeTests(unittest.TestCase):
    def test_capitalizes_words_separated_by_underscores(self):
        original = "1_01_-_George_Strait_-_Ocean_Front_Property_-_All_My_Exs_Live_in_Texas.mp3"
        expected = "1_01_-_George_Strait_-_Ocean_Front_Property_-_All_My_Exs_Live_In_Texas.mp3"
        self.assertEqual(filename_capitalize.capitalize_filename(original), expected)

    def test_preserves_internal_casing_and_lowercases_extension(self):
        self.assertEqual(
            filename_capitalize.capitalize_filename("mcdonald-rock_and_roll.FLAC"),
            "Mcdonald-Rock_And_Roll.flac",
        )


if __name__ == "__main__":
    unittest.main()
