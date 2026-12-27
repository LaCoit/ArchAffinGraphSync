#include "PublishDialog.hpp"
#include "ResourceIds.hpp"

namespace GraphicSync {

namespace {

enum { PublishId = 1, CancelId, SetLabelId, SetPopUpId, SheetListId, AllId, NoneId, NoteId };
enum : short { TickTab = 1, NameTab = 2 };
const short TickWidth = 28;

GS::UniString Text (const char* utf8)
{
	return GS::UniString (utf8, CC_UTF8);
}

}


PublishDialog::PublishDialog (const std::vector<GS::UniString>& sets, size_t selected, ReadSheets reader) :
	DG::ModalDialog	(ACAPI_GetOwnResModule (), ID_PUBLISH_DIALOG, ACAPI_GetOwnResModule ()),
	readSheets		(std::move (reader)),
	publishButton	(GetReference (), PublishId),
	cancelButton	(GetReference (), CancelId),
	setLabel		(GetReference (), SetLabelId),
	setPopUp		(GetReference (), SetPopUpId),
	sheetList		(GetReference (), SheetListId),
	allButton		(GetReference (), AllId),
	noneButton		(GetReference (), NoneId),
	note			(GetReference (), NoteId)
{
	const short width = sheetList.GetItemWidth ();
	sheetList.SetTabFieldCount (2);
	sheetList.SetTabFieldProperties (TickTab, 0, TickWidth, DG::ListBox::Center, DG::ListBox::NoTruncate, false);
	sheetList.SetTabFieldProperties (NameTab, TickWidth, width, DG::ListBox::Left, DG::ListBox::EndTruncate, false);

	for (const GS::UniString& name : sets) {
		setPopUp.AppendItem ();
		setPopUp.SetItemText (setPopUp.GetItemCount (), name);
	}
	setPopUp.SelectItem (static_cast<short> (selected + 1));
	ShowSet ();

	Attach (*this);
	publishButton.Attach (*this);
	cancelButton.Attach (*this);
	allButton.Attach (*this);
	noneButton.Attach (*this);
	setPopUp.Attach (*this);
	sheetList.Attach (*this);
}


PublishDialog::~PublishDialog ()
{
	sheetList.Detach (*this);
	setPopUp.Detach (*this);
	noneButton.Detach (*this);
	allButton.Detach (*this);
	cancelButton.Detach (*this);
	publishButton.Detach (*this);
	Detach (*this);
}


size_t PublishDialog::SelectedSet () const
{
	return static_cast<size_t> (setPopUp.GetSelectedItem () - 1);
}


std::vector<size_t> PublishDialog::TickedSheets () const
{
	std::vector<size_t> ticked;
	for (size_t i = 0; i < rows.size (); ++i) {
		if (rows[i].ticked)
			ticked.push_back (i);
	}
	return ticked;
}


void PublishDialog::ShowSet ()
{
	GS::UniString text;
	rows = readSheets (SelectedSet (), text);
	note.SetText (text);
	sheetList.DeleteItem (DG::ListBox::AllItems);
	for (size_t i = 0; i < rows.size (); ++i) {
		sheetList.AppendItem ();
		sheetList.SetTabItemText (static_cast<short> (i + 1), NameTab, rows[i].text);
		ShowTick (i);
	}
	UpdateButton ();
}


void PublishDialog::ShowTick (size_t index)
{
	sheetList.SetTabItemText (static_cast<short> (index + 1), TickTab, Text (rows[index].ticked ? "\xE2\x98\x91" : "\xE2\x98\x90"));
}


void PublishDialog::UpdateButton ()
{
	const size_t count = TickedSheets ().size ();
	publishButton.SetText (Text (("Enviar (" + std::to_string (count) + ")").c_str ()));
	publishButton.SetStatus (count > 0);
}


void PublishDialog::ButtonClicked (const DG::ButtonClickEvent& ev)
{
	if (ev.GetSource () == &publishButton) {
		PostCloseRequest (DG::ModalDialog::Accept);
	} else if (ev.GetSource () == &cancelButton) {
		PostCloseRequest (DG::ModalDialog::Cancel);
	} else {
		for (size_t i = 0; i < rows.size (); ++i) {
			rows[i].ticked = ev.GetSource () == &allButton;
			ShowTick (i);
		}
		UpdateButton ();
	}
}


void PublishDialog::PopUpChanged (const DG::PopUpChangeEvent&)
{
	ShowSet ();
}


void PublishDialog::ListBoxClicked (const DG::ListBoxClickEvent& ev)
{
	const short item = ev.GetListItem ();
	if (item < 1 || static_cast<size_t> (item) > rows.size ())
		return;
	const size_t index = static_cast<size_t> (item - 1);
	rows[index].ticked = !rows[index].ticked;
	ShowTick (index);
	UpdateButton ();
}

}
