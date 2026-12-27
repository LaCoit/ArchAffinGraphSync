#pragma once

#include "APIEnvir.h"
#include "ACAPinc.h"
#include "DGModule.hpp"

#include <functional>
#include <string>
#include <vector>

namespace GraphicSync {

struct SheetRow {
	GS::UniString	text;
	bool			ticked = false;
};

// Escolher o Publisher Set (qualquer um) e as folhas. Um clique numa folha põe ou tira o visto.
class PublishDialog : public DG::ModalDialog,
					  public DG::PanelObserver,
					  public DG::ButtonItemObserver,
					  public DG::PopUpObserver,
					  public DG::ListBoxObserver
{
public:
	// readSheets (índice do set, nota a mostrar) devolve as folhas desse set.
	using ReadSheets = std::function<std::vector<SheetRow> (size_t, GS::UniString&)>;

	PublishDialog (const std::vector<GS::UniString>& sets, size_t selected, ReadSheets readSheets);
	~PublishDialog ();

	size_t				SelectedSet () const;
	std::vector<size_t>	TickedSheets () const;

private:
	void ButtonClicked (const DG::ButtonClickEvent& ev) override;
	void PopUpChanged (const DG::PopUpChangeEvent& ev) override;
	void ListBoxClicked (const DG::ListBoxClickEvent& ev) override;

	void ShowSet ();
	void ShowTick (size_t index);
	void UpdateButton ();

	ReadSheets				readSheets;
	std::vector<SheetRow>	rows;

	DG::Button				publishButton;
	DG::Button				cancelButton;
	DG::LeftText			setLabel;
	DG::PopUp				setPopUp;
	DG::SingleSelListBox	sheetList;
	DG::Button				allButton;
	DG::Button				noneButton;
	DG::LeftText			note;
};

}
