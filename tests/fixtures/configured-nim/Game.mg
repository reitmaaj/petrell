module Game;
export Game, Move, Digit;

Game := Players Eol Pile Eol (Move Eol)+;
Players := "players " Player " " Player;
Player := White | Black;
White := "white";
Black := "black";
Pile := "pile " Digit;
Digit := [1-9];
Eol ~= "\r"? "\n";
Move;
