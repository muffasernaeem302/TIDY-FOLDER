from tidyfolder.categories import category_for


def test_extension_categories_case_insensitive_and_extensionless():
    assert category_for("photo.JPG") == "Images"
    assert category_for("notes.PDF") == "Documents"
    assert category_for("readme") == "Others"
    assert category_for("archive.unknown") == "Others"
